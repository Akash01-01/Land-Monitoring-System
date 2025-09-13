from .models import Notification, User, Camera, db
from datetime import datetime

class MotionNotificationService:
    """Service to handle motion detection notifications"""
    
    @staticmethod
    def send_motion_notification(camera_id, message, app=None):
        """
        Send motion detection notification to all client users
        
        Args:
            camera_id: ID of the camera where motion was detected
            message: Message describing the motion detection
            app: Flask app instance for context
        """
        try:
            # Use the provided app or try to get current app
            if app:
                with app.app_context():
                    MotionNotificationService._create_notifications(camera_id, message)
            else:
                # Try without app context (fallback)
                MotionNotificationService._create_notifications(camera_id, message)
                
        except Exception as e:
            print(f"Error sending motion notification: {e}")
    
    @staticmethod
    def _create_notifications(camera_id, message):
        """Create notification records in database"""
        try:
            # Get camera information
            camera = Camera.query.get(camera_id)
            camera_name = camera.name if camera else f"Camera {camera_id}"
            
            # Get all client users (non-admin)
            client_users = User.query.filter_by(is_admin=False).all()
            
            # Create notification for ALL client users
            notifications_created = 0
            for user in client_users:
                notification = Notification(
                    user_id=user.id,
                    title='Motion Detected',
                    message=f'Motion detected on {camera_name}',
                    notification_type='urgent',
                    is_read=False,
                    created_at=datetime.now()
                )
                db.session.add(notification)
                notifications_created += 1
            
            # Commit all notifications
            db.session.commit()
            
            print(f"✅ Motion notification sent to {notifications_created} client users for {camera_name}")
            
        except Exception as e:
            print(f"❌ Error creating motion notifications: {e}")
            try:
                db.session.rollback()
            except:
                pass
                
        except Exception as e:
            print(f"❌ Error sending motion notification: {e}")
            try:
                db.session.rollback()
            except:
                pass
    
    @staticmethod
    def get_user_motion_notifications(user_id, limit=10):
        """
        Get recent motion notifications for a user
        
        Args:
            user_id: ID of the user
            limit: Maximum number of notifications to return
            
        Returns:
            List of motion notifications
        """
        try:
            notifications = Notification.query.filter_by(
                user_id=user_id,
                notification_type='urgent'
            ).filter(
                Notification.title.like('%Motion%')
            ).order_by(
                Notification.created_at.desc()
            ).limit(limit).all()
            
            return notifications
            
        except Exception as e:
            print(f"Error getting motion notifications: {e}")
            return []
    
    @staticmethod
    def mark_motion_notifications_read(user_id):
        """
        Mark all motion notifications as read for a user
        
        Args:
            user_id: ID of the user
        """
        try:
            notifications = Notification.query.filter_by(
                user_id=user_id,
                notification_type='urgent',
                is_read=False
            ).filter(
                Notification.title.like('%Motion%')
            ).all()
            
            for notification in notifications:
                notification.is_read = True
            
            db.session.commit()
            print(f"Marked {len(notifications)} motion notifications as read for user {user_id}")
            
        except Exception as e:
            print(f"Error marking motion notifications as read: {e}")
            db.session.rollback()
