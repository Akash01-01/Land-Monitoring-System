import subprocess
import threading
import time
from flask import Response, stream_with_context, current_app

class AudioStreamer:
    def __init__(self, rtsp_url):
        self.rtsp_url = rtsp_url
        self.process = None
        self.lock = threading.Lock()

    def stop_existing_process(self):
        # Clean up any existing process first
        with self.lock:
            if self.process and self.process.poll() is None:
                try:
                    self.process.terminate()
                    self.process.wait(timeout=1)
                except Exception as e:
                    print(f"Error terminating previous audio process: {e}")
                    try:
                        self.process.kill()
                    except Exception as e2:
                        print(f"Error killing previous audio process: {e2}")

    def stream_audio(self):
        # Stop any previous process to flush old buffers
        self.stop_existing_process()

        # Ultra-low latency FFmpeg command for real-time audio streaming
        command = [
            'ffmpeg',
            '-y',
            '-rtsp_transport', 'tcp',
            '-fflags', '+nobuffer+fastseek+flush_packets',
            '-flags', '+low_delay',
            '-strict', 'experimental',
            '-avoid_negative_ts', 'make_zero',
            '-use_wallclock_as_timestamps', '1',
            '-i', self.rtsp_url,
            '-vn',
            '-f', 'mp3',
            '-acodec', 'libmp3lame',
            '-ar', '16000',
            '-ac', '1',
            '-b:a', '32k',
            '-frame_size', '288',
            '-preset', 'ultrafast',
            '-tune', 'zerolatency',
            '-probesize', '32',
            '-analyzeduration', '0',
            '-max_delay', '0',
            '-']

        # Create new process with minimal buffering for real-time streaming
        with self.lock:
            self.process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, bufsize=0)
            process = self.process

        def generate():
            try:
                while True:
                    if process.poll() is not None:
                        break
                    # Read ultra-small chunks for minimal latency
                    data = process.stdout.read(256)
                    if not data:
                        break
                    yield data
            except (GeneratorExit, BrokenPipeError):
                print("Audio stream generator exit or broken pipe: cleaning up.")
            except Exception as e:
                current_app.logger.error(f"Audio streaming error: {e}")
            finally:
                try:
                    if process and process.poll() is None:
                        process.terminate()
                        process.wait(timeout=1)
                except Exception as e:
                    print(f"Error terminating audio process in finally: {e}")
                    try:
                        process.kill()
                    except Exception as e2:
                        print(f"Error killing audio process in finally: {e2}")

        return Response(stream_with_context(generate()),
                       mimetype='audio/mpeg',
                       headers={
                           'Cache-Control': 'no-cache, no-store, must-revalidate, max-age=0',
                           'Pragma': 'no-cache',
                           'Expires': '0',
                           'Access-Control-Allow-Origin': '*',
                           'Access-Control-Allow-Methods': 'GET',
                           'Access-Control-Allow-Headers': 'Content-Type',
                           'Accept-Ranges': 'none',
                           'Content-Type': 'audio/mpeg',
                           'Transfer-Encoding': 'chunked',
                           'Connection': 'keep-alive'
                       })
