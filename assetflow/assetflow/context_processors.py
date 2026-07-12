from .models import Notification

def notifications_processor(request):
    if request.user and request.user.is_authenticated:
        unread = Notification.objects.filter(user=request.user, is_read=False).order_by('-created_at')
        return {
            'unread_notifs': unread,
            'unread_notifs_count': unread.count()
        }
    return {
        'unread_notifs': [],
        'unread_notifs_count': 0
    }
