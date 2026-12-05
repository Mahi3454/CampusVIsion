import os
import threading
import time
from pathlib import Path

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

import cv2
import numpy as np
import torch
from ultralytics import YOLO

MODEL_PATH = Path(os.getenv("YOLO_MODEL_PATH") or Path(__file__).resolve().parent / "models" / "yolov8l-face.pt")
MODEL_URL = "https://github.com/akanametov/yolo-face/releases/download/1.0.0/yolov8l-face.pt"
DET_CONF = 0.50
IMGSZ = 1280
NMS_IOU = 0.35
TILE_FRACTION = 0.65
CONNECT_RETRIES = 3
RETRY_DELAY_SECONDS = 10
WARMUP_FRAMES = 5
OPEN_TIMEOUT_MS = 10_000
READ_TIMEOUT_MS = 10_000


class RealtimeHeadcount:
    def __init__(self):
        self._lock = threading.RLock()
        self._model_lock = threading.Lock()
        self._model = None
        self._device = 0 if torch.cuda.is_available() else "cpu"
        self._thread = None
        self._stop_event = None
        self._interval_seconds = 300
        self._states = {}
        self._frames = {}

    def _load_model(self):
        with self._model_lock:
            if self._model is None:
                if not MODEL_PATH.is_file():
                    raise FileNotFoundError(
                        f"YOLO weights not found at {MODEL_PATH}. Download {MODEL_PATH.name} "
                        f"from {MODEL_URL} or set YOLO_MODEL_PATH."
                    )
                self._model = YOLO(str(MODEL_PATH))
            return self._model

    @staticmethod
    def _open_capture(url):
        params = [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, OPEN_TIMEOUT_MS,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC, READ_TIMEOUT_MS,
        ]
        try:
            return cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
        except TypeError:
            return cv2.VideoCapture(url, cv2.CAP_FFMPEG)

    def _grab_frame(self, url, stop_event):
        last_error = "Unknown RTSP stream error."
        for attempt in range(CONNECT_RETRIES):
            if stop_event.is_set():
                raise RuntimeError("Monitoring paused.")
            capture = self._open_capture(url)
            try:
                if capture.isOpened():
                    for _ in range(WARMUP_FRAMES):
                        capture.grab()
                    ok, frame = capture.read()
                    if ok and frame is not None and frame.size:
                        return frame
                    last_error = "Connected to the RTSP stream but could not read a frame."
                else:
                    last_error = "Could not open RTSP stream. Check the URL, camera/network access, and FFmpeg."
            finally:
                capture.release()
            if attempt + 1 < CONNECT_RETRIES and stop_event.wait(RETRY_DELAY_SECONDS):
                raise RuntimeError("Monitoring paused.")
        raise RuntimeError(last_error)

    def _detect(self, frame, capacity):
        model = self._load_model()
        height, width = frame.shape[:2]
        tile_width, tile_height = int(width * TILE_FRACTION), int(height * TILE_FRACTION)
        x_starts = sorted({0, max(0, width - tile_width)})
        y_starts = sorted({0, max(0, height - tile_height)})
        detections = []

        with self._model_lock:
            for y in y_starts:
                for x in x_starts:
                    tile = frame[y:y + tile_height, x:x + tile_width]
                    if tile.size == 0:
                        continue
                    result = model.predict(
                        tile, conf=DET_CONF, iou=0.5, imgsz=IMGSZ, max_det=300,
                        device=self._device, verbose=False,
                    )[0]
                    if result.boxes is None or len(result.boxes) == 0:
                        continue
                    boxes = result.boxes.xyxy.cpu().numpy()
                    scores = result.boxes.conf.cpu().numpy()
                    for (x1, y1, x2, y2), score in zip(boxes, scores):
                        left = max(0, int(x1) + x)
                        top = max(0, int(y1) + y)
                        right = min(width, int(x2) + x)
                        bottom = min(height, int(y2) + y)
                        if right > left and bottom > top:
                            detections.append((left, top, right - left, bottom - top, float(score)))

        if detections:
            boxes = [[x, y, w, h] for x, y, w, h, _ in detections]
            scores = [score for _, _, _, _, score in detections]
            indices = cv2.dnn.NMSBoxes(boxes, scores, DET_CONF, NMS_IOU)
            detections = [detections[int(index)] for index in np.array(indices).flatten()] if len(indices) else []

        count = min(len(detections), capacity)
        annotated = frame.copy()
        for x, y, w, h, score in detections:
            cv2.rectangle(annotated, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(annotated, f"{score:.2f}", (x, max(20, y - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        cv2.putText(annotated, f"Detected {count}/{capacity}", (15, 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 0), 2)
        height, width = annotated.shape[:2]
        if width > 1280:
            annotated = cv2.resize(
                annotated, (1280, int(height * 1280 / width)), interpolation=cv2.INTER_AREA
            )
        ok, encoded = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise RuntimeError("Could not encode the annotated camera frame.")
        return count, encoded.tobytes()

    def _set_state(self, cameras, state, error=None):
        with self._lock:
            for camera in cameras:
                self._states[camera["id"]] = {
                    "room_code": camera["room_code"],
                    "state": state,
                    "last_error": error,
                    "last_processed": self._states.get(camera["id"], {}).get("last_processed"),
                    "configured": True,
                }

    def start(self, cameras, interval_seconds, on_detection):
        configured = [camera for camera in cameras if camera.get("rtsp_url")]
        if not configured:
            raise ValueError("No RTSP URLs are configured. Set RTSP_URL in backend/.env.")
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("Monitoring is already running or still stopping.")
            self._interval_seconds = interval_seconds
            self._stop_event = threading.Event()
            self._states = {
                camera["id"]: {
                    "room_code": camera["room_code"], "state": "starting",
                    "last_error": None, "last_processed": None, "configured": True,
                }
                for camera in configured
            }
            self._thread = threading.Thread(
                target=self._run, args=(configured, on_detection, self._stop_event),
                name="campusvision-yolo-monitor", daemon=True,
            )
            self._thread.start()

    def _run(self, cameras, on_detection, stop_event):
        sources = {}
        for camera in cameras:
            sources.setdefault(camera["rtsp_url"], []).append(camera)
        next_sample = time.monotonic()
        try:
            while not stop_event.is_set():
                for url, targets in sources.items():
                    if stop_event.is_set():
                        break
                    self._set_state(targets, "connecting")
                    try:
                        self._load_model()
                        frame = self._grab_frame(url, stop_event)
                        representative = max(targets, key=lambda camera: camera["capacity"])
                        count, jpeg = self._detect(frame, representative["capacity"])
                        if stop_event.is_set():
                            break
                        timestamp = time.time()
                        for camera in targets:
                            room_count = min(count, camera["capacity"])
                            on_detection(camera, room_count, timestamp, jpeg)
                            with self._lock:
                                self._frames[camera["id"]] = jpeg
                                self._states[camera["id"]].update(
                                    state="online", last_error=None, last_processed=timestamp
                                )
                    except Exception as error:
                        if not stop_event.is_set():
                            self._set_state(targets, "stream_error", str(error))
                            print(f"YOLO monitoring error for {', '.join(c['room_code'] for c in targets)}: {error}")
                next_sample += self._interval_seconds
                if next_sample <= time.monotonic():
                    next_sample = time.monotonic() + self._interval_seconds
                wait = max(0, next_sample - time.monotonic())
                if stop_event.wait(wait):
                    break
        finally:
            with self._lock:
                for camera in cameras:
                    state = self._states.get(camera["id"])
                    if state and state["state"] not in ("stream_error",):
                        state["state"] = "paused"

    def pause(self):
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                return
            self._stop_event.set()
            for state in self._states.values():
                state["state"] = "paused"

    def status(self):
        with self._lock:
            running = bool(self._thread and self._thread.is_alive() and not self._stop_event.is_set())
            return {
                "running": running,
                "interval_seconds": self._interval_seconds,
                "rooms": list(self._states.values()),
            }

    def frame(self, camera_id):
        with self._lock:
            return self._frames.get(camera_id)


monitor = RealtimeHeadcount()
