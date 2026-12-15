# AI Behavioral Surveillance & Asset Protection System

Privacy-conscious behavioral surveillance platform built with YOLOv8, OpenCV, Django REST Framework, and React.
# AI Behavioral Surveillance & Asset Protection System

Privacy-conscious behavioral surveillance platform built with YOLOv8, OpenCV, Django REST Framework, and React.
Outputs candidate events for human verification—no facial recognition or biometric profiling.

## Phase 1 Quickstart (Windows 11 + PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch==2.5.1 torchvision==0.20.1 --index-url [https://download.pytorch.org/whl/cu124](https://download.pytorch.org/whl/cu124)
pip install -r requirements.txt
Copy-Item .env.example .env
python scripts/check_env.py
python -m vision_engine.main