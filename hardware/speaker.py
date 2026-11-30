import queue
import subprocess
import threading


class Speaker:
    """
    Text-to-speech through the speaker.
    Runs in a background thread so the camera window
    never freezes while SightWise is talking.
    """

    def __init__(self, rate=150, voice="en-us+f3"):
        self.rate = str(rate)
        self.voice = voice
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def _worker(self):
        while True:
            text = self._queue.get()

            if text is None:
                self._queue.task_done()
                break

            try:
                tts = subprocess.Popen(
                    ["espeak-ng", "-v", self.voice, "-s", self.rate, "--stdout", text],
                    stdout=subprocess.PIPE,
                )
                subprocess.run(["aplay", "-q", "-D", "plughw:Headphones"], stdin=tts.stdout)
                tts.stdout.close()
                tts.wait()
            except Exception as e:
                print(f"[SPEAKER ERROR] {e}")
            finally:
                self._queue.task_done()

    def speak(self, text, wait=False):
        """Queue text to be spoken. wait=True blocks until it finishes."""
        if not text:
            return
        self._queue.put(str(text))
        if wait:
            self._queue.join()

    def stop(self):
        """Shut down the speaker thread."""
        self._queue.put(None)
