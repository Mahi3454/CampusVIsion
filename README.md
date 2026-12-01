# CampusVision

Live classroom headcount monitoring using the YOLO face detector and RTSP camera streams. Detected counts feed the existing classroom overview, time-slot history, analytics, and CSV exports. The application stores counts and serves the latest annotated frame; it does not identify people.

All configured classrooms currently use the RTSP URL from the supplied notebook. Set a room-specific `RTSP_URL_<ROOM_CODE>` in `backend/.env` when its camera URL is available.

## Setup

1. Create the PostgreSQL database:

   ```powershell
   createdb campusvision
   ```

2. Copy `.env.example` to `backend/.env`, or merge its settings into the existing `backend/.env`. Set `DATABASE_URL` and update `RTSP_URL` if needed. The room-specific RTSP settings currently inherit the same URL.

3. Download the notebook's YOLO face weights into `backend/models/yolov8l-face.pt`:

   ```powershell
   New-Item -ItemType Directory -Force backend\models
   Invoke-WebRequest `
     -Uri https://github.com/akanametov/yolo-face/releases/download/1.0.0/yolov8l-face.pt `
     -OutFile backend\models\yolov8l-face.pt
   ```

   If you store the weights elsewhere, set `YOLO_MODEL_PATH` in `backend/.env`.

4. Install and start the backend:

   ```powershell
   cd backend
   pip install -r requirements.txt
   uvicorn app:app --reload
   ```

5. In another terminal, start the frontend:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

   Open `http://localhost:5173`. On any classroom page, choose a capture interval and select **Start Monitoring**. The first count and annotated frame appear after the model loads and connects to the RTSP camera.

The default capture interval is five minutes, as in the notebook. The camera must be reachable from the backend machine; RTSP credentials belong in the local `.env`, not source control. On startup, existing rows marked `DEMO` and their derived summaries are removed; the application no longer seeds synthetic headcount history. Historical records and reports will populate as real samples are captured.
