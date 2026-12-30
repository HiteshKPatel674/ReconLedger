from django.urls import path
from .views import VoiceTranscribeView, VoiceInterpretView, VoiceExecuteView

urlpatterns = [
    path('transcribe/', VoiceTranscribeView.as_view(), name='voice_transcribe'),
    path('interpret/', VoiceInterpretView.as_view(), name='voice_interpret'),
    path('execute/', VoiceExecuteView.as_view(), name='voice_execute'),
]
