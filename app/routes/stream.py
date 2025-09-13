from app.stream_manager import stream_manager
from flask import Blueprint, Response, send_file
from app.models import Camera
import time
import cv2
from app.audio_streamer import AudioStreamer

stream_bp = Blueprint('stream', __name__)

def generate_frames(camera):
    stream = stream_manager.get_or_start_stream(camera.id, camera.rtsp_url)
    try:
        while True:
            frame = stream.get_frame()
            if frame is not None:
                # Ultra-fast JPEG encoding for minimal latency
                ret, buffer = cv2.imencode('.jpg', frame, [
                    cv2.IMWRITE_JPEG_QUALITY, 60,  # Lower quality for faster encoding
                    cv2.IMWRITE_JPEG_OPTIMIZE, 0,  # Disable optimization for speed
                    cv2.IMWRITE_JPEG_PROGRESSIVE, 0  # Disable progressive for faster encoding
                ])
                if ret:
                    frame_bytes = buffer.tobytes()
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n'
                           b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' + 
                           frame_bytes + b'\r\n')
            else:
                # Yield a default image if no frame is available
                try:
                    with open('app/static/images/loginimage.jpg', 'rb') as f:
                        default_frame = f.read()
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n'
                           b'Content-Length: ' + str(len(default_frame)).encode() + b'\r\n\r\n' + 
                           default_frame + b'\r\n')
                except:
                    # If default image fails, create a simple error frame
                    import numpy as np
                    error_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                    cv2.putText(error_frame, 'Camera Offline', (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                    ret, buffer = cv2.imencode('.jpg', error_frame)
                    if ret:
                        frame_bytes = buffer.tobytes()
                        yield (b'--frame\r\n'
                               b'Content-Type: image/jpeg\r\n'
                               b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' + 
                               frame_bytes + b'\r\n')
            # Match audio frame rate exactly for perfect synchronization
            time.sleep(0.033)  # ~30 FPS to match audio processing rate
    except GeneratorExit:
        print("Client disconnected from video stream, cleaning up.")
        try:
            # Release stream resources on disconnect
            if hasattr(stream, 'release'):
                stream.release()
            if hasattr(stream_manager, 'stop_stream'):
                stream_manager.stop_stream(camera.id)
        except Exception as e:
            print(f"Error during stream cleanup: {e}")
    finally:
        try:
            if hasattr(stream, 'release'):
                stream.release()
            if hasattr(stream_manager, 'stop_stream'):
                stream_manager.stop_stream(camera.id)
        except Exception as e:
            print(f"Error during final stream cleanup: {e}")

def generate_frames(camera):
    stream = stream_manager.get_or_start_stream(camera.id, camera.rtsp_url)
    while True:
        frame = stream.get_frame()
        if frame is not None:
            # Ultra-fast JPEG encoding for minimal latency
            ret, buffer = cv2.imencode('.jpg', frame, [
                cv2.IMWRITE_JPEG_QUALITY, 60,  # Lower quality for faster encoding
                cv2.IMWRITE_JPEG_OPTIMIZE, 0,  # Disable optimization for speed
                cv2.IMWRITE_JPEG_PROGRESSIVE, 0  # Disable progressive for faster encoding
            ])
            if ret:
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n'
                       b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' + 
                       frame_bytes + b'\r\n')
        else:
            # Yield a default image if no frame is available
            try:
                with open('app/static/images/loginimage.jpg', 'rb') as f:
                    default_frame = f.read()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n'
                       b'Content-Length: ' + str(len(default_frame)).encode() + b'\r\n\r\n' + 
                       default_frame + b'\r\n')
            except:
                # If default image fails, create a simple error frame
                import numpy as np
                error_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(error_frame, 'Camera Offline', (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                ret, buffer = cv2.imencode('.jpg', error_frame)
                if ret:
                    frame_bytes = buffer.tobytes()
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n'
                           b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' + 
                           frame_bytes + b'\r\n')
        
        # Match audio frame rate exactly for perfect synchronization
        time.sleep(0.033)  # ~30 FPS to match audio processing rate

@stream_bp.route('/stream/<int:camera_id>')
def stream_camera(camera_id):
    camera = Camera.query.get_or_404(camera_id)
    try:
        # Enhanced response headers for better streaming performance
        response = Response(generate_frames(camera),
                          mimetype='multipart/x-mixed-replace; boundary=frame',
                          headers={
                              'Cache-Control': 'no-cache, no-store, must-revalidate',
                              'Pragma': 'no-cache',
                              'Expires': '0',
                              'Access-Control-Allow-Origin': '*',
                              'Connection': 'close'
                          })
        return response
    except Exception:
        # If streaming completely fails, return a static default image
        return send_file('static/images/loginimage.jpg', mimetype='image/jpeg')

@stream_bp.route('/restart/<int:camera_id>')
def restart_camera_stream(camera_id):
    """Restart a camera stream - useful when URL changes"""
    camera = Camera.query.get_or_404(camera_id)
    try:
        stream_manager.restart_stream(camera_id, camera.rtsp_url)
        return {'status': 'success', 'message': f'Stream restarted for camera {camera_id}'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

@stream_bp.route('/audio/<int:camera_id>')
def stream_audio(camera_id):
    try:
        camera = Camera.query.get_or_404(camera_id)
        audio_streamer = AudioStreamer(camera.rtsp_url)
        return audio_streamer.stream_audio()
    except Exception as e:
        # Return a simple error response if audio fails
        from flask import jsonify
        return jsonify({'error': 'Audio stream unavailable'}), 500
