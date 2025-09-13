// Enhanced client-side activity detection using TensorFlow.js MoveNet
class ActivityDetector {
    constructor() {
        this.detector = null;
        this.isModelLoaded = false;
        this.activityHistory = new Map(); // Track activity history for stability
        this.confidenceThreshold = 0.3;  // Lower threshold for better detection // Minimum confidence for pose detection
        this.activities = {
            'standing': { color: '#10b981', priority: 1 },
            'sitting': { color: '#f59e0b', priority: 2 },
            'walking': { color: '#3b82f6', priority: 3 },
            'typing': { color: '#06b6d4', priority: 4 },
            'stretching': { color: '#84cc16', priority: 5 },
            'clapping': { color: '#ec4899', priority: 6 },
            'raising_hand': { color: '#8b5cf6', priority: 7 },
            'waving': { color: '#ef4444', priority: 8 },
            'jumping': { color: '#f97316', priority: 9 }
        };
    }

    async init() {
        try {
            console.log('Loading TensorFlow.js and pose detection model...');
            
            // Load TensorFlow.js
            if (typeof tf === 'undefined') {
                await this.loadScript('https://cdn.jsdelivr.net/npm/@tensorflow/tfjs@4.16.0/dist/tf.min.js');
            }
            
            // Load pose detection
            if (typeof poseDetection === 'undefined') {
                await this.loadScript('https://cdn.jsdelivr.net/npm/@tensorflow-models/pose-detection@2.1.3/dist/pose-detection.min.js');
            }

            // Initialize detector with better settings
            this.detector = await poseDetection.createDetector(
                poseDetection.SupportedModels.MoveNet,
                {
                    modelType: poseDetection.movenet.modelType.SINGLEPOSE_LIGHTNING,
                    enableSmoothing: true,
                    minPoseScore: 0.25,
                    multiPoseMaxDimension: 256
                }
            );
            
            this.isModelLoaded = true;
            console.log('✅ Activity detection model loaded successfully');
            return true;
        } catch (error) {
            console.error('❌ Failed to load activity detection:', error);
            return false;
        }
    }

    loadScript(src) {
        return new Promise((resolve, reject) => {
            const script = document.createElement('script');
            script.src = src;
            script.onload = resolve;
            script.onerror = reject;
            document.head.appendChild(script);
        });
    }

    // Stabilize activity detection by tracking history
    getStableActivity(cameraId, currentActivity) {
        if (!this.activityHistory.has(cameraId)) {
            this.activityHistory.set(cameraId, []);
        }
        
        const history = this.activityHistory.get(cameraId);
        history.push(currentActivity);
        
        // Keep only last 3 detections for faster response
        if (history.length > 3) {
            history.shift();
        }
        
        // For interesting activities, show immediately
        const interestingActivities = ['waving', 'jumping', 'raising_hand', 'clapping', 'stretching', 'typing'];
        if (interestingActivities.includes(currentActivity)) {
            return currentActivity;
        }
        
        // Count occurrences for basic activities
        const counts = {};
        history.forEach(activity => {
            counts[activity] = (counts[activity] || 0) + 1;
        });
        
        // Return most frequent activity
        const mostFrequent = Object.keys(counts).reduce((a, b) => counts[a] > counts[b] ? a : b);
        
        // For first detection or if we have consistent results, show it
        return counts[mostFrequent] >= 2 || history.length === 1 ? mostFrequent : currentActivity;
    }

    detectActivity(keypoints) {
        if (!keypoints || keypoints.length < 17) return 'no_person';

        const poses = this.extractKeyPoints(keypoints);
        
        // Check if we have enough visible keypoints for reliable detection
        const visibleKeypoints = Object.keys(poses).length;
        if (visibleKeypoints < 8) return 'person_detected';

        // Priority-based detection (higher priority activities checked first)
        
        // High confidence activities
        if (this.isJumping(poses)) return 'jumping';
        if (this.isWaving(poses)) return 'waving';
        if (this.isRaisingHand(poses)) return 'raising_hand';
        if (this.isClapping(poses)) return 'clapping';
        
        // Medium confidence activities
        if (this.isStretching(poses)) return 'stretching';
        if (this.isTyping(poses)) return 'typing';
        
        // Lower confidence activities (basic postures)
        if (this.isSitting(poses)) return 'sitting';
        if (this.isWalking(poses)) return 'walking';
        if (this.isStanding(poses)) return 'standing';
        
        return 'person_detected';
    }

    extractKeyPoints(keypoints) {
        const poses = {};
        const keypointNames = [
            'nose', 'left_eye', 'right_eye', 'left_ear', 'right_ear',
            'left_shoulder', 'right_shoulder', 'left_elbow', 'right_elbow',
            'left_wrist', 'right_wrist', 'left_hip', 'right_hip',
            'left_knee', 'right_knee', 'left_ankle', 'right_ankle'
        ];

        keypoints.forEach((kp, index) => {
            if (index < keypointNames.length && kp.score > this.confidenceThreshold) {
                poses[keypointNames[index]] = { x: kp.x, y: kp.y, score: kp.score };
            }
        });

        return poses;
    }

    // Improved detection algorithms
    isWaving(poses) {
        const { left_wrist, right_wrist, left_shoulder, right_shoulder, left_elbow, right_elbow } = poses;
        
        // Check left hand waving
        if (left_wrist && left_shoulder && left_elbow) {
            const isLeftHandUp = left_wrist.y < left_shoulder.y - 30;
            const isLeftArmExtended = Math.abs(left_wrist.x - left_shoulder.x) > 40;
            if (isLeftHandUp && isLeftArmExtended) return true;
        }
        
        // Check right hand waving
        if (right_wrist && right_shoulder && right_elbow) {
            const isRightHandUp = right_wrist.y < right_shoulder.y - 30;
            const isRightArmExtended = Math.abs(right_wrist.x - right_shoulder.x) > 40;
            if (isRightHandUp && isRightArmExtended) return true;
        }
        
        return false;
    }

    isJumping(poses) {
        const { left_hip, right_hip, left_knee, right_knee, left_ankle, right_ankle } = poses;
        if (!left_hip || !right_hip || !left_knee || !right_knee) return false;
        
        const avgHipY = (left_hip.y + right_hip.y) / 2;
        const avgKneeY = (left_knee.y + right_knee.y) / 2;
        
        // Feet off ground or hips much higher than knees
        const isAirborne = avgHipY < avgKneeY - 50;
        
        // Check if ankles are close to hips (legs bent up)
        if (left_ankle && right_ankle) {
            const avgAnkleY = (left_ankle.y + right_ankle.y) / 2;
            const legsUp = avgAnkleY < avgHipY + 80;
            return isAirborne || legsUp;
        }
        
        return isAirborne;
    }

    isRaisingHand(poses) {
        const { left_wrist, right_wrist, nose, left_shoulder, right_shoulder } = poses;
        if (!nose) return false;
        
        // Hand raised above head level
        const leftHandRaised = left_wrist && left_wrist.y < nose.y - 20;
        const rightHandRaised = right_wrist && right_wrist.y < nose.y - 20;
        
        // Make sure it's not waving (hand should be more centered)
        if (leftHandRaised && left_shoulder) {
            const isWaving = Math.abs(left_wrist.x - left_shoulder.x) > 60;
            if (!isWaving) return true;
        }
        
        if (rightHandRaised && right_shoulder) {
            const isWaving = Math.abs(right_wrist.x - right_shoulder.x) > 60;
            if (!isWaving) return true;
        }
        
        return false;
    }

    isClapping(poses) {
        const { left_wrist, right_wrist, left_shoulder, right_shoulder } = poses;
        if (!left_wrist || !right_wrist || !left_shoulder || !right_shoulder) return false;
        
        // Hands close together
        const handsDistance = Math.sqrt(
            Math.pow(left_wrist.x - right_wrist.x, 2) + 
            Math.pow(left_wrist.y - right_wrist.y, 2)
        );
        
        // Hands in front of chest area
        const chestLevel = (left_shoulder.y + right_shoulder.y) / 2;
        const handsAtChestLevel = Math.abs(((left_wrist.y + right_wrist.y) / 2) - chestLevel) < 100;
        
        return handsDistance < 60 && handsAtChestLevel;
    }

    isStretching(poses) {
        const { left_wrist, right_wrist, left_shoulder, right_shoulder } = poses;
        if (!left_wrist || !right_wrist || !left_shoulder || !right_shoulder) return false;
        
        // Arms extended wide
        const leftArmExtended = Math.abs(left_wrist.x - left_shoulder.x) > 120;
        const rightArmExtended = Math.abs(right_wrist.x - right_shoulder.x) > 120;
        
        // Arms roughly at shoulder level
        const leftArmLevel = Math.abs(left_wrist.y - left_shoulder.y) < 80;
        const rightArmLevel = Math.abs(right_wrist.y - right_shoulder.y) < 80;
        
        return (leftArmExtended && leftArmLevel) || (rightArmExtended && rightArmLevel);
    }

    isTyping(poses) {
        const { left_wrist, right_wrist, left_elbow, right_elbow, left_shoulder, right_shoulder } = poses;
        if (!left_wrist || !right_wrist || !left_elbow || !right_elbow) return false;
        
        // Hands relatively close together
        const handsDistance = Math.abs(left_wrist.x - right_wrist.x);
        
        // Elbows bent (wrists below elbows)
        const leftElbowBent = left_wrist.y > left_elbow.y - 20;
        const rightElbowBent = right_wrist.y > right_elbow.y - 20;
        
        // Hands in typing position (below shoulders, above lap)
        const shoulderLevel = left_shoulder && right_shoulder ? (left_shoulder.y + right_shoulder.y) / 2 : 0;
        const handsBelow = shoulderLevel > 0 && left_wrist.y > shoulderLevel && right_wrist.y > shoulderLevel;
        
        return handsDistance < 150 && leftElbowBent && rightElbowBent && handsBelow;
    }

    isWalking(poses) {
        const { left_ankle, right_ankle, left_knee, right_knee } = poses;
        if (!left_ankle || !right_ankle || !left_knee || !right_knee) return false;
        
        // Legs in walking stance (one foot forward)
        const feetSeparation = Math.abs(left_ankle.x - right_ankle.x);
        const kneesSeparation = Math.abs(left_knee.x - right_knee.x);
        
        return feetSeparation > 50 || kneesSeparation > 40;
    }

    isSitting(poses) {
        const { left_hip, right_hip, left_knee, right_knee } = poses;
        if (!left_hip || !right_hip || !left_knee || !right_knee) return false;
        
        const avgHipY = (left_hip.y + right_hip.y) / 2;
        const avgKneeY = (left_knee.y + right_knee.y) / 2;
        
        // Hips and knees at similar level (bent legs)
        return Math.abs(avgHipY - avgKneeY) < 80;
    }

    isStanding(poses) {
        const { left_hip, right_hip, left_knee, right_knee, left_ankle, right_ankle } = poses;
        if (!left_hip || !right_hip || !left_knee || !right_knee) return false;
        
        const avgHipY = (left_hip.y + right_hip.y) / 2;
        const avgKneeY = (left_knee.y + right_knee.y) / 2;
        
        // Straight posture: hips above knees
        const uprightPosture = avgHipY < avgKneeY - 20;
        
        // If ankles are visible, they should be below knees
        if (left_ankle && right_ankle) {
            const avgAnkleY = (left_ankle.y + right_ankle.y) / 2;
            return uprightPosture && avgKneeY < avgAnkleY;
        }
        
        return uprightPosture;
    }

    async processVideo(videoElement, canvasElement, labelElement, cameraId) {
        if (!this.isModelLoaded || !videoElement || videoElement.readyState < 2) {
            if (labelElement) {
                labelElement.textContent = 'LOADING...';
                labelElement.style.backgroundColor = '#6b7280';
            }
            return;
        }

        try {
            const poses = await this.detector.estimatePoses(videoElement);
            const ctx = canvasElement.getContext('2d');
            
            // Set canvas size to match video
            if (canvasElement.width !== videoElement.videoWidth || canvasElement.height !== videoElement.videoHeight) {
                canvasElement.width = videoElement.videoWidth || videoElement.offsetWidth;
                canvasElement.height = videoElement.videoHeight || videoElement.offsetHeight;
            }
            
            // Clear canvas
            ctx.clearRect(0, 0, canvasElement.width, canvasElement.height);
            
            if (poses && poses.length > 0) {
                const keypoints = poses[0].keypoints;
                
                // Draw pose keypoints
                keypoints.forEach(kp => {
                    if (kp.score > this.confidenceThreshold) {
                        ctx.beginPath();
                        ctx.arc(kp.x, kp.y, 3, 0, 2 * Math.PI);
                        ctx.fillStyle = '#00ff00';
                        ctx.fill();
                    }
                });

                // Detect activity with stability
                const rawActivity = this.detectActivity(keypoints);
                const stableActivity = this.getStableActivity(cameraId, rawActivity);
                
                if (labelElement) {
                    if (stableActivity === 'no_person') {
                        labelElement.textContent = 'NO PERSON';
                        labelElement.className = 'activity-label-external no-person';
                    } else if (stableActivity === 'person_detected') {
                        labelElement.textContent = 'PERSON DETECTED';
                        labelElement.className = 'activity-label-external person-detected';
                    } else {
                        const activityInfo = this.activities[stableActivity];
                        labelElement.textContent = stableActivity.replace('_', ' ').toUpperCase();
                        labelElement.className = `activity-label-external ${stableActivity}`;
                    }
                    
                    // Update confidence display
                    const confidenceElement = document.getElementById(`activity-confidence-${cameraId}`);
                    if (confidenceElement && poses && poses.length > 0) {
                        const avgConfidence = poses[0].keypoints.reduce((sum, kp) => sum + kp.score, 0) / poses[0].keypoints.length;
                        confidenceElement.textContent = `${Math.round(avgConfidence * 100)}% confidence`;
                    }
                    
                    // Update activity history display
                    const historyElement = document.getElementById(`activity-history-${cameraId}`);
                    if (historyElement && this.activityHistory[cameraId]) {
                        const recentActivities = this.activityHistory[cameraId].slice(-5).reverse();
                        const historyHtml = recentActivities.map((activity, index) => {
                            const timestamp = new Date().toLocaleTimeString();
                            return `<div class="activity-history-item">${activity.replace('_', ' ').toUpperCase()}</div>`;
                        }).join('');
                        historyElement.innerHTML = historyHtml;
                    }
                }
            } else if (labelElement) {
                labelElement.textContent = 'NO PERSON';
                labelElement.className = 'activity-label-external no-person';
            }
        } catch (error) {
            console.error('Error processing video:', error);
            if (labelElement) {
                labelElement.textContent = 'ERROR';
                labelElement.className = 'activity-label-external no-person';
            }
        }
    }
}

// Global activity detector instance
window.activityDetector = new ActivityDetector();

// Initialize when DOM is ready
document.addEventListener('DOMContentLoaded', async function() {
    console.log('Initializing enhanced activity detection...');
    const success = await window.activityDetector.init();
    
    if (success) {
        console.log('✅ Enhanced activity detection ready!');
        
        // Add visual indicator that detection is loaded
        const indicator = document.createElement('div');
        indicator.innerHTML = '🤖 Enhanced Activity Detection: READY';
        indicator.style.cssText = `
            position: fixed; top: 10px; right: 10px; z-index: 10000;
            background: #10b981; color: white; padding: 8px 16px;
            border-radius: 8px; font-weight: bold; font-size: 14px;
        `;
        document.body.appendChild(indicator);
        setTimeout(() => indicator.remove(), 5000);
    } else {
        console.error('❌ Enhanced activity detection failed to initialize');
    }
});