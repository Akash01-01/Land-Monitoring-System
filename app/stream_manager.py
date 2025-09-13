import threading
import time
import cv2
from .motion_detector import MotionDetector

class StreamManager:
    def __init__(self, app=None):
        self.streams = {}  # camera_id: StreamWorker
        self.app = app

    def set_app(self, app):
        """Set the Flask app instance"""
        self.app = app

    def get_or_start_stream(self, camera_id, rtsp_url):
        if camera_id not in self.streams:
            self.streams[camera_id] = StreamWorker(rtsp_url, camera_id, self.app)
            self.streams[camera_id].start()
        self.streams[camera_id].touch()
        return self.streams[camera_id]

    def stop_all_streams(self):
        """Stop all active streams"""
        for stream in self.streams.values():
            stream.stop()
        self.streams.clear()

    def restart_stream(self, camera_id, rtsp_url):
        """Restart a specific stream"""
        if camera_id in self.streams:
            self.streams[camera_id].stop()
            del self.streams[camera_id]
        return self.get_or_start_stream(camera_id, rtsp_url)

stream_manager = StreamManager()


class StreamWorker(threading.Thread):
    def __init__(self, rtsp_url, camera_id=None, app=None):
        super().__init__()
        self.rtsp_url = rtsp_url
        self.camera_id = camera_id
        self.app = app
        self.last_access = time.time()
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        
        # Motion detection setup - high thresholds for significant movement only
        self.motion_detector = MotionDetector(
            sensitivity=25000,   # High threshold - only detects significant movement
            min_area=3000       # Large minimum area - filters out small movements
        )
        
        # Set up motion notification callback
        if app:
            def motion_callback(camera_id, timestamp):
                try:
                    from .motion_notification_service import MotionNotificationService
                    message = f"Motion detected at {timestamp.strftime('%H:%M:%S')}"
                    MotionNotificationService.send_motion_notification(camera_id, message, app)
                except Exception as e:
                    print(f"Motion notification error for camera {camera_id}: {e}")
            self.motion_detector.set_motion_callback(motion_callback, camera_id)
        
        print(f"StreamWorker initialized for camera {camera_id} with URL: {rtsp_url}")
        print(f"📊 Motion Settings: sensitivity={25000}, min_area={3000} (high threshold for significant movement only)")

    def touch(self):
        """Update last access time"""
        self.last_access = time.time()

    def get_frame(self):
        """Get the latest frame"""
        with self.lock:
            return self.frame

    def run(self):
        """Main streaming loop"""
        cap = None
        retry_count = 0
        max_retries = 5
        try:
            while self.running:
                try:
                    if cap is None:
                        print(f"🔗 Connecting to camera {self.camera_id}: {self.rtsp_url}")
                        cap = cv2.VideoCapture(self.rtsp_url)
                        # Ultra-optimized OpenCV settings for minimal latency and real-time streaming
                        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        cap.set(cv2.CAP_PROP_FPS, 30)
                        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('M', 'J', 'P', 'G'))
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        if hasattr(cv2, 'CAP_PROP_OPEN_TIMEOUT_MSEC'):
                            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 1000)
                        if hasattr(cv2, 'CAP_PROP_READ_TIMEOUT_MSEC'):
                            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1000)
                        if not cap.isOpened():
                            print(f"❌ Failed to connect to {self.rtsp_url}")
                            retry_count += 1
                            if retry_count >= max_retries:
                                print(f"❌ Max retries reached for camera {self.camera_id}")
                                # Optionally notify admin here
                                break
                            time.sleep(5)
                            continue
                        print(f"✅ Connected to camera {self.camera_id}")
                        retry_count = 0

                    ret, frame = cap.read()
                    if ret:
                        try:
                            motion_detected = self.motion_detector.detect_motion(frame)
                            if motion_detected:
                                print(f"🚨 Motion detected in camera {self.camera_id}")
                        except Exception as e:
                            print(f"Motion detection error for camera {self.camera_id}: {e}")
                        with self.lock:
                            self.frame = frame
                    else:
                        print(f"📡 Connection lost for camera {self.camera_id}, reconnecting...")
                        cap.release()
                        cap = None
                        time.sleep(2)
                        continue

                    if time.time() - self.last_access > 300:
                        print(f"⏹️ Stopping inactive stream for camera {self.camera_id}")
                        break

                    time.sleep(0.033)

                except Exception as e:
                    print(f"❌ Error in stream worker for camera {self.camera_id}: {e}")
                    if cap:
                        cap.release()
                    cap = None
                    time.sleep(5)
        finally:
            if cap:
                cap.release()
            print(f"🔌 Stream worker stopped for camera {self.camera_id}")
def flask_stream_generator(stream_worker):
    """
    Flask streaming generator for video frames with proper GeneratorExit handling.
    Usage in Flask route:
    return Response(flask_stream_generator(stream_worker), mimetype='multipart/x-mixed-replace; boundary=frame')
    """
    try:
        while True:
            frame = stream_worker.get_frame()
            if frame is not None:
                # Encode frame as JPEG
                ret, jpeg = cv2.imencode('.jpg', frame)
                if ret:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            time.sleep(0.033)
    except GeneratorExit:
        print(f"GeneratorExit: Flask stream closed for camera {getattr(stream_worker, 'camera_id', None)}")
    except Exception as e:
        print(f"Error in flask_stream_generator: {e}")
    finally:
        # Optionally stop the stream worker if needed
        pass

    def stop(self):
        """Stop the stream worker"""
        self.running = False
