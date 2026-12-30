from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from .models import Notification
from .serializers import NotificationSerializer
from customers.services import get_merchant_for_user

class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Notification.objects.none()
            
        queryset = Notification.objects.filter(merchant=merchant)
        
        is_read_param = self.request.query_params.get('is_read')
        if is_read_param is not None:
            is_read = is_read_param.lower() == 'true'
            queryset = queryset.filter(is_read=is_read)
            
        return queryset

class NotificationDetailView(generics.UpdateAPIView, generics.RetrieveAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        merchant = get_merchant_for_user(self.request.user)
        if not merchant:
            return Notification.objects.none()
        return Notification.objects.filter(merchant=merchant)
        
    def patch(self, request, *args, **kwargs):
        # We only allow updating the is_read field
        instance = self.get_object()
        is_read = request.data.get('is_read')
        
        if is_read is not None:
            instance.is_read = bool(is_read)
            instance.save(update_fields=['is_read', 'updated_at'])
            
        return Response(self.get_serializer(instance).data)
        
    def put(self, request, *args, **kwargs):
        return self.patch(request, *args, **kwargs)

class MarkAllNotificationsReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        merchant = get_merchant_for_user(request.user)
        if not merchant:
            return Response({"detail": "Merchant not found."}, status=status.HTTP_403_FORBIDDEN)
            
        Notification.objects.filter(merchant=merchant, is_read=False).update(is_read=True)
        return Response({"detail": "All notifications marked as read."}, status=status.HTTP_200_OK)
