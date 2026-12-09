import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

from core.model_manager import VisionManager


def main():

    vision = VisionManager()

    print("\n=== TEST 1: SET OUTDOOR MODE ===")

    vision.set_location_mode("outdoor")

    print("Location mode:")
    print(vision.get_location_mode())

    print("\n=== TEST 2: LOAD OUTDOOR ===")

    model = vision.load_detection_model()

    print("Model loaded:")
    print(model is not None)

    print("Active task:")
    print(vision.get_active_task())

    print("\n=== TEST 3: SWITCH TO INDOOR ===")

    vision.set_location_mode("indoor")

    model = vision.load_detection_model()

    print("Model loaded:")
    print(model is not None)

    print("Location mode:")
    print(vision.get_location_mode())

    print("Active task:")
    print(vision.get_active_task())

    print("\n=== TEST 4: CURRENCY ===")

    model = vision.load_currency_model()

    print("Currency model loaded:")
    print(model is not None)

    print("Active task:")
    print(vision.get_active_task())

    print("\n=== TEST 5: OCR ===")

    vision.prepare_ocr()

    print("Active task:")
    print(vision.get_active_task())

    print("Model loaded:")
    print(vision.is_model_loaded())

    print("\n=== TEST 6: RETURN TO OUTDOOR ===")

    vision.set_location_mode("outdoor")

    model = vision.load_detection_model()

    print("Outdoor model loaded:")
    print(model is not None)

    print("Location mode:")
    print(vision.get_location_mode())

    print("Active task:")
    print(vision.get_active_task())

    print("\n=== TEST 7: SHUTDOWN ===")

    vision.shutdown()

    print("Model loaded:")
    print(vision.is_model_loaded())

    print("Active task:")
    print(vision.get_active_task())

    print("\n=== ALL TESTS COMPLETE ===")


if __name__ == "__main__":
    main()
