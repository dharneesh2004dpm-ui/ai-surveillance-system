# Setup & Troubleshooting Guide (Windows 11)
1. py -3.11 -m venv .venv && .\.venv\Scripts\Activate.ps1
2. pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu124
3. pip install -r requirements.txt && pip install -r backend/requirements.txt
4. python backend/manage.py makemigrations authentication surveillance incidents && python backend/manage.py migrate
5. cd frontend && npm install