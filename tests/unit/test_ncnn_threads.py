"""cap_ncnn_threads: ncnn nets created afterwards use config.NCNN_THREADS (set before model load)."""
import pytest


def test_new_nets_get_the_thread_cap():
    ncnn = pytest.importorskip("ncnn")
    from modules.perception.detector import cap_ncnn_threads
    cap_ncnn_threads(3)
    cap_ncnn_threads(3)                      # idempotent: no subclass of a subclass
    assert ncnn.Net().opt.num_threads == 3
    assert ncnn.Net._sw_base.__name__ == "Net"
