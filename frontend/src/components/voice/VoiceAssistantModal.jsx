import React, { useState, useRef, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Mic, X, Loader2, CheckCircle2, AlertTriangle, Square } from 'lucide-react';
import axiosInstance from '../../api/axios';
import { useNavigate } from 'react-router-dom';

export default function VoiceAssistantModal({ isOpen, onClose, onActionComplete }) {
  const [state, setState] = useState('ready'); // ready, recording, transcribing, transcript_ready, understanding, confirmation, success, error
  const [mediaRecorder, setMediaRecorder] = useState(null);
  const [transcript, setTranscript] = useState('');
  const [intentData, setIntentData] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const audioChunks = useRef([]);
  const cancelRecordingRef = useRef(false);
  const navigate = useNavigate();

  const resetState = useCallback(() => {
    setState('ready');
    setTranscript('');
    setIntentData(null);
    setErrorMessage('');
    audioChunks.current = [];
    if (mediaRecorder && mediaRecorder.state === 'recording') {
      cancelRecordingRef.current = true;
      mediaRecorder.stop();
    }
  }, [mediaRecorder]);

  useEffect(() => {
    if (!isOpen) resetState();
  }, [isOpen, resetState]);

  const startRecording = async () => {
    try {
      cancelRecordingRef.current = false;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunks.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        stream.getTracks().forEach(track => track.stop());
        if (!cancelRecordingRef.current) void processAudio();
        cancelRecordingRef.current = false;
      };

      setMediaRecorder(recorder);
      recorder.start();
      setState('recording');
    } catch {
      setState('error');
      setErrorMessage('Microphone access denied or not available.');
    }
  };

  const stopRecording = () => {
    if (mediaRecorder && mediaRecorder.state === 'recording') {
      mediaRecorder.stop();
      setState('transcribing');
    }
  };

  const processAudio = async () => {
    const audioBlob = new Blob(audioChunks.current, { type: 'audio/webm' });
    const formData = new FormData();
    formData.append('audio', audioBlob, 'recording.webm');

    setState('transcribing');

    try {
      const response = await axiosInstance.post('/voice/transcribe/', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      
      const { transcript } = response.data;
      setTranscript(transcript);
      setState('transcript_ready');
    } catch (error) {
      setState('error');
      const isNetworkOrUnavailable = !error.response || error.response.status >= 502;
      setErrorMessage(
        isNetworkOrUnavailable
          ? 'Local AI transcription service is currently unavailable. Verify the backend and local voice dependencies are running.'
          : (error.response?.data?.error || 'Unable to transcribe the recording.')
      );
    }
  };

  const interpretTranscript = async () => {
    if (!transcript.trim()) {
      setState('error');
      setErrorMessage("I couldn't hear anything. Please try again.");
      return;
    }

    setState('understanding');

    try {
      const response = await axiosInstance.post('/voice/interpret/', {
        transcript: transcript
      });
      
      const { requires_clarification, message, actions } = response.data;
      
      if (requires_clarification) {
        setState('error');
        setErrorMessage(message);
        return;
      }
      
      setIntentData(actions);
      
      const hasFinancial = actions.some(a => ['RECORD_PAYMENT', 'CREATE_INVOICE'].includes(a.intent));
      if (hasFinancial) {
        setState('confirmation');
      } else if (actions.length > 0) {
        handleNonFinancialIntent(actions[0].intent, actions[0]);
      } else {
        setState('error');
        setErrorMessage("No valid actions found.");
      }
    } catch (error) {
      setState('error');
      const isUnavailable = !error.response || error.response.status >= 502 || /ollama|connection refused|unreachable/i.test(String(error.response?.data?.error || ''));
      setErrorMessage(
        isUnavailable
          ? 'Local Ollama AI service appears unreachable (expected on 127.0.0.1:11434). Start Ollama to interpret voice commands. Bill OCR does not require Ollama.'
          : (error.response?.data?.error || "I understood the speech, but couldn't determine the requested action.")
      );
    }
  };

  const handleNonFinancialIntent = (intent, data) => {
    setState('success');
    setTimeout(() => {
      onClose();
      switch(intent) {
        case 'SHOW_CUSTOMER':
          if (data.customer_id && onActionComplete) {
            onActionComplete('OPEN_CUSTOMER', data.customer_id);
          }
          break;
        case 'SHOW_PENDING_PAYMENTS':
          navigate('/dashboard/customers?payment_status=pending');
          break;
        case 'SHOW_INVOICE':
          if (data.invoice_id && onActionComplete) {
            onActionComplete('OPEN_INVOICE', data.invoice_id);
          } else {
             navigate('/dashboard/invoices');
          }
          break;
        case 'SHOW_REVIEW_QUEUE':
          navigate('/dashboard/reconciliation');
          break;
        case 'DASHBOARD_SUMMARY':
          navigate('/dashboard');
          break;
        case 'REPORT_SUMMARY':
          navigate('/reports');
          break;
        default:
          break;
      }
    }, 1500);
  };

  const confirmActions = async () => {
    setState('processing');
    try {
      await axiosInstance.post('/voice/execute/', { actions: intentData });
      setState('success');
      setTimeout(() => {
        onClose();
        if (onActionComplete) onActionComplete('REFRESH_DASHBOARD');
      }, 1500);
    } catch (error) {
      setState('error');
      setErrorMessage(error.response?.data?.error || 'Failed to execute actions.');
    }
  };

  if (!isOpen) return null;

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-[95] flex items-center justify-center p-3 sm:p-4">
        <motion.div 
          initial={{ opacity: 0 }} 
          animate={{ opacity: 1 }} 
          exit={{ opacity: 0 }}
          className="fixed inset-0 bg-[#02050e]/75 backdrop-blur-md"
          onClick={['processing', 'transcribing', 'understanding'].includes(state) ? undefined : onClose}
        />
        <motion.div 
          initial={{ opacity: 0, scale: 0.95, y: 20 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95, y: 20 }}
          className="relative bg-[#0c1428]/95 border border-blue-400/25 text-[#f5f7ff] rounded-3xl shadow-2xl shadow-black/70 w-full max-w-md max-h-[90dvh] overflow-y-auto flex flex-col backdrop-blur-2xl"
        >
          {/* Header */}
          <div className="flex justify-between items-center px-6 py-5 bg-gradient-to-r from-[#0b1526] to-[#142a4c] text-white">
            <div className="flex items-center gap-3">
              <div className="p-2.5 bg-blue-500/20 border border-blue-400/30 rounded-xl text-blue-200">
                <Mic className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base font-bold tracking-tight">AI Voice Assistant</h2>
                <p className="text-[11px] text-slate-300">Signed approval required for financial actions</p>
              </div>
            </div>
            <button onClick={onClose} disabled={['processing', 'transcribing', 'understanding'].includes(state)} aria-label="Close AI assistant" className="p-2 text-slate-300 hover:text-white hover:bg-white/10 rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-50">
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Content */}
          <div className="p-6 flex flex-col items-center justify-center min-h-[250px]">
            
            {state === 'ready' && (
              <div className="text-center space-y-6">
                <p className="text-gray-500">Tap the microphone to start.</p>
                <button 
                  onClick={startRecording}
                  className="w-20 h-20 bg-brand-600 hover:bg-brand-700 text-white rounded-full flex items-center justify-center mx-auto shadow-lg shadow-brand-500/30 transition-all hover:scale-105 active:scale-95"
                >
                  <Mic className="w-8 h-8" />
                </button>
                <p className="text-xs text-gray-400">Try: "Rahul paid 300 rupees for invoice INV-009"</p>
              </div>
            )}

            {state === 'recording' && (
              <div className="text-center space-y-6">
                <p className="text-brand-600 font-medium animate-pulse">Listening...</p>
                <button 
                  onClick={stopRecording}
                  className="w-20 h-20 bg-red-500 hover:bg-red-600 text-white rounded-full flex items-center justify-center mx-auto shadow-lg shadow-red-500/30 transition-all hover:scale-105 active:scale-95"
                >
                  <Square className="w-8 h-8 fill-current" />
                </button>
                <div className="flex justify-center gap-1">
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{animationDelay: '0ms'}}></span>
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{animationDelay: '150ms'}}></span>
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{animationDelay: '300ms'}}></span>
                </div>
              </div>
            )}

            {state === 'transcribing' && (
              <div className="text-center space-y-4">
                <Loader2 className="w-12 h-12 text-brand-600 animate-spin mx-auto" />
                <p className="text-gray-500">Transcribing your voice...</p>
              </div>
            )}

            {state === 'transcript_ready' && (
              <div className="w-full space-y-5">
                <div className="text-sm font-semibold text-gray-900 border-b pb-2">You said:</div>
                <textarea
                  value={transcript}
                  onChange={(e) => setTranscript(e.target.value)}
                  className="w-full p-3 border border-gray-200 rounded-xl text-gray-700 focus:ring-2 focus:ring-brand-500 focus:border-brand-500 min-h-[100px] resize-none"
                  placeholder="Type or edit your transcript..."
                />
                
                <div className="flex gap-3">
                  <button 
                    onClick={resetState}
                    className="flex-1 py-3 px-4 bg-gray-100 text-gray-700 font-medium rounded-xl hover:bg-gray-200 transition-colors"
                  >
                    Record Again
                  </button>
                  <button 
                    onClick={interpretTranscript}
                    className="flex-1 py-3 px-4 bg-brand-600 text-white font-semibold rounded-xl hover:bg-brand-700 transition-colors shadow-md shadow-brand-500/20"
                  >
                    Continue
                  </button>
                </div>
              </div>
            )}

            {state === 'understanding' && (
              <div className="text-center space-y-4">
                <Loader2 className="w-12 h-12 text-brand-600 animate-spin mx-auto" />
                <p className="text-gray-500">Understanding your request...</p>
              </div>
            )}

            {state === 'processing' && (
              <div className="text-center space-y-4">
                <Loader2 className="w-12 h-12 text-brand-600 animate-spin mx-auto" />
                <p className="text-gray-500">Processing payment...</p>
              </div>
            )}

            {state === 'error' && (
              <div className="text-center space-y-4 w-full">
                <AlertTriangle className="w-12 h-12 text-amber-500 mx-auto" />
                <p className="text-gray-900 font-medium">{errorMessage}</p>
                {transcript && (
                  <div className="mt-4 text-left border-t pt-4">
                    <p className="text-xs text-gray-500 mb-1">Transcript:</p>
                    <p className="text-sm text-gray-700 bg-gray-50 p-3 rounded-lg italic">"{transcript}"</p>
                  </div>
                )}
                <button 
                  onClick={resetState}
                  className="mt-4 px-6 py-2 bg-gray-100 text-gray-700 font-medium rounded-xl hover:bg-gray-200 transition-colors"
                >
                  Try Again
                </button>
              </div>
            )}

            {state === 'confirmation' && intentData && (
              <div className="w-full space-y-5">
                <div className="bg-white border border-gray-200 rounded-xl p-4 shadow-sm">
                  <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Transcript</h3>
                  <div className="text-gray-900 font-medium italic">
                    "{transcript}"
                  </div>
                </div>
                
                <div className="bg-white border border-gray-200 rounded-xl p-4 shadow-sm">
                  <h3 className="text-xs font-semibold text-brand-600 uppercase tracking-wider mb-3 border-b pb-2 border-gray-100">AI Understood</h3>
                  <div className="space-y-4 text-sm">
                    {intentData.map((action, idx) => {
                      if (!['RECORD_PAYMENT', 'CREATE_INVOICE'].includes(action.intent)) return null;
                      return (
                        <div key={idx} className="border-b last:border-0 pb-3 last:pb-0">
                          <div className="font-semibold text-brand-600 mb-2">
                            Action {idx + 1}: {action.intent === 'CREATE_INVOICE' ? 'Create Invoice' : 'Record Payment'}
                          </div>
                          {action.customer_name && (
                            <div className="flex justify-between mt-1">
                              <span className="text-gray-500">Customer:</span>
                              <span className="font-medium text-gray-900">{action.customer_name}</span>
                            </div>
                          )}
                          {action.amount && (
                            <div className="flex justify-between mt-1">
                              <span className="text-gray-500">Amount:</span>
                              <span className="font-medium text-green-600">₹{action.amount.toLocaleString('en-IN')}</span>
                            </div>
                          )}
                          {action.invoice_number && (
                            <div className="flex justify-between mt-1">
                              <span className="text-gray-500">Invoice:</span>
                              <span className="font-medium text-gray-900">{action.invoice_number}</span>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                </div>
                <div className="flex gap-3">
                  <button 
                    onClick={resetState}
                    className="flex-1 py-3 px-4 bg-gray-100 text-gray-700 font-medium rounded-xl hover:bg-gray-200 transition-colors"
                  >
                    Cancel
                  </button>
                  <button 
                    onClick={confirmActions}
                    className="flex-1 py-3 px-4 bg-brand-600 text-white font-semibold rounded-xl hover:bg-brand-700 transition-colors shadow-md shadow-brand-500/20"
                  >
                    Confirm Actions
                  </button>
                </div>
              </div>
            )}

            {state === 'success' && (
              <div className="text-center space-y-4">
                <motion.div
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: "spring", bounce: 0.5 }}
                >
                  <CheckCircle2 className="w-16 h-16 text-green-500 mx-auto" />
                </motion.div>
                <p className="text-gray-900 font-medium text-lg">Request Processed</p>
                {intentData && Array.isArray(intentData) && intentData[0]?.intent && !['RECORD_PAYMENT', 'CREATE_INVOICE'].includes(intentData[0]?.intent) && (
                  <p className="text-gray-500 text-sm">Opening {intentData[0]?.intent?.replace('SHOW_', '')?.replace('_', ' ')?.toLowerCase()}...</p>
                )}
              </div>
            )}

          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
