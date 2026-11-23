import cv2
import torch
import sys
from pathlib import Path

# Add YOLOX directory to Python path
YOLOX_DIR = Path(__file__).resolve().parent / "YOLOX"
sys.path.insert(0, str(YOLOX_DIR))

from yolox.exp import get_exp
from tools.demo import Predictor


# 1. Load YOLOX experiment configuration
exp_file = YOLOX_DIR / "exps" / "default" / "yolox_nano.py"
if not exp_file.exists():
    exp_file = Path("exps/default/yolox_nano.py")

exp = get_exp(str(exp_file), None)

exp.test_conf = 0.25
exp.nmsthre = 0.45
exp.test_size = (416, 416)


# 2. Initialize model
model = exp.get_model()
model.eval()


# 3. Load pretrained weights
model_path = Path(__file__).resolve().parent / "models" / "yolox_nano.pth"
if not model_path.exists():
    model_path = Path("../models/yolox_nano.pth")

checkpoint = torch.load(
    str(model_path),
    map_location="cpu"
)

model.load_state_dict(checkpoint["model"])


# 4. Initialize predictor
predictor = Predictor(
    model,
    exp,
    device="cpu",
    fp16=False
)


# 5. Read input image
image_path = Path(__file__).resolve().parent / "test_images" / "people.jpg"
if not image_path.exists():
    image_path = Path("../test_images/people.jpg")

image = cv2.imread(str(image_path))

if image is None:
    raise FileNotFoundError("Input image not found!")


# 6. Run inference
outputs, img_info = predictor.inference(image)


# 7. Filter persons and draw bounding boxes
if outputs[0] is not None:

    detections = outputs[0].cpu().numpy()

    for detection in detections:

        x1, y1, x2, y2 = detection[:4]

        confidence = detection[4] * detection[5]
        class_id = int(detection[6])

        # COCO dataset: Person class ID = 0
        if class_id == 0:

            ratio = img_info["ratio"]

            x1, y1, x2, y2 = (
                int(x1 / ratio),
                int(y1 / ratio),
                int(x2 / ratio),
                int(y2 / ratio)
            )

            cv2.rectangle(
                image,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            label = f"Person: {confidence:.2f}"

            cv2.putText(
                image,
                label,
                (x1, y1 - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )


# 8. Save output
output_path = Path(__file__).resolve().parent / "outputs" / "detected_people.jpg"
if not output_path.parent.exists():
    output_path = Path("../outputs/detected_people.jpg")

cv2.imwrite(str(output_path), image)

print("Person detection completed!")
print("Output saved successfully!")