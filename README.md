# ГИС-ассистент: Якутск
pip install -r requirements.txt
export YC_FOLDER_ID=<folder_id>
export YC_IAM_TOKEN=<iam_token>   # или YC_API_KEY=<api-ключ сервисного аккаунта>
python app.py   ->  http://localhost:5000
Windows (PowerShell): $env:YC_FOLDER_ID="..."; $env:YC_IAM_TOKEN="..."
