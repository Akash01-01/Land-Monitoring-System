import cv2
import numpy as np
import threading
import time
from datetime import datetime

class MotionDetector:
    def __init__(self, sensitivity=25000, min_area=3000):
        """
        Simple and reliable motion detector like Tapo cameras
        
        Args:
            sensitivity: Motion sensitivity threshold (higher = less sensitive)
            min_area: Minimum area for motion detection
        """
        self.sensitivity = sensitivity
        self.min_area = min_area
        
        # Simple background subtraction
        self.background_subtractor = cv2.createBackgroundSubtractorMOG2(
            detectShadows=True,
            varThreshold=50,
            history=300
        )
        
        # Motion tracking
        self.motion_detected = False
        self.last_motion_time = None
        self.motion_callback = None
        self.camera_id = None
        
        # Simple frame differencing
        self.prev_frame = None
        self.frame_count = 0
        
        # Motion parameters for sustained detection
        self.motion_frames = 0
        self.required_frames = 3  # Require 3 consecutive frames for motion
        self.cooldown_seconds = 5  # 5 second cooldown between alerts
        self.last_notification_time = None
        
    def set_motion_callback(self, callback, camera_id):
        """Set callback function to be called when motion is detected"""
        self.motion_callback = callback
        self.camera_id = camera_id
    
    def detect_motion(self, frame):
        """
        Simple motion detection like Tapo cameras
        
        Args:
            frame: OpenCV frame/image
            
        Returns:
            bool: True if motion detected, False otherwise
        """
        if frame is None:
            return False
            
        try:
            self.frame_count += 1
            current_time = datetime.now()
            
            # Check cooldown period
            if (self.last_notification_time and 
                (current_time - self.last_notification_time).total_seconds() < self.cooldown_seconds):
                return False
            
            # Convert to grayscale and resize for faster processing
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (21, 21), 0)
            
            # Initialize previous frame
            if self.prev_frame is None:
                self.prev_frame = gray
                return False
            
            # Calculate frame difference (simple approach like Tapo)
            frame_diff = cv2.absdiff(self.prev_frame, gray)
            
            # Apply threshold
            threshold = cv2.threshold(frame_diff, 30, 255, cv2.THRESH_BINARY)[1]
            
            # Dilate to fill gaps
            threshold = cv2.dilate(threshold, None, iterations=2)
            
            # Find contours
            contours, _ = cv2.findContours(threshold, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            # Check for significant motion
            motion_areas = []
            for contour in contours:
                area = cv2.contourArea(contour)
                if area > self.min_area:
                    # Simple shape check
                    x, y, w, h = cv2.boundingRect(contour)
                    aspect_ratio = float(w) / h
                    
                    # Accept reasonable shapes (not too thin)
                    if 0.3 < aspect_ratio < 4.0 and w > 50 and h > 50:
                        motion_areas.append(area)
            
            # Update previous frame every few frames
            if self.frame_count % 3 == 0:
                self.prev_frame = gray
            
            # Check if motion is significant
            total_area = sum(motion_areas)
            has_motion = len(motion_areas) > 0 and total_area > self.sensitivity
            
            if has_motion:
                self.motion_frames += 1
            else:
                self.motion_frames = 0
            
            # Trigger notification if motion is sustained
            if self.motion_frames >= self.required_frames and not self.motion_detected:
                self.motion_detected = True
                self.last_motion_time = current_time
                self.last_notification_time = current_time
                self.motion_frames = 0
                
                if self.motion_callback and self.camera_id:
                    threading.Thread(
                        target=self.motion_callback,
                        args=(self.camera_id, self.last_motion_time),
                        daemon=True
                    ).start()
                
                return True
            
            # Reset motion flag after no motion
            elif not has_motion and self.motion_detected:
                if self.last_motion_time and (current_time - self.last_motion_time).total_seconds() > 3:
                    self.motion_detected = False
            
            return False
            
        except Exception as e:
            return False
    
    def get_motion_frame(self, frame):
        """
        Get frame with motion detection overlay (for debugging)
        """
        if frame is None:
            return frame
        
        try:
            # Simple overlay - just return original frame
            return frame
        except Exception as e:
            return frame