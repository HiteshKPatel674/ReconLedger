import React, { useState, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, UploadCloud, FileText, CheckCircle2, AlertCircle, RefreshCw } from 'lucide-react';
import axiosInstance, { getApiErrorMessage } from '../../api/axios';
import { modalOverlayVariants, modalContentVariants } from '../../styles/animations';

const PROVIDERS = [
  { id: 'HDFC', name: 'HDFC Bank' },
  { id: 'SBI', name: 'State Bank of India' },
  { id: 'GENERIC', name: 'Generic CSV Format' },
];

export default function ImportBankStatementModal({ isOpen, onClose, onSuccess }) {
  const [provider, setProvider] = useState('HDFC');
  const [file, setFile] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  
  const fileInputRef = useRef(null);

  React.useEffect(() => {
    if (isOpen) {
      setProvider('HDFC');
      setFile(null);
      setError('');
      setResult(null);
      setIsUploading(false);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFile = e.dataTransfer.files[0];
      validateAndSetFile(droppedFile);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const validateAndSetFile = (selectedFile) => {
    setError('');
    if (!selectedFile.name.toLowerCase().endsWith('.csv')) {
      setError('Please select a valid CSV file.');
      return;
    }
    if (selectedFile.size > 5 * 1024 * 1024) {
      setError('File size exceeds 5MB limit.');
      return;
    }
    setFile(selectedFile);
  };

  const handleImport = async () => {
    if (!file) {
      setError('Please select a file to upload.');
      return;
    }
    
    setIsUploading(true);
    setError('');
    
    const formData = new FormData();
    formData.append('provider', provider);
    formData.append('file', file);
    
    try {
      const res = await axiosInstance.post('/payments/import-statement/', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });
      
      const jobId = res.data.job_id;
      pollJobStatus(jobId);
    } catch (err) {
      console.error(err);
      setError(getApiErrorMessage(err, 'An error occurred during import.'));
      setIsUploading(false);
    }
  };

  const pollJobStatus = async (jobId) => {
    try {
      const res = await axiosInstance.get(`/payments/import-jobs/${jobId}/`);
      const job = res.data;
      
      if (['COMPLETED', 'PARTIAL_FAILURE', 'FAILED'].includes(job.status)) {
        setResult(job);
        setIsUploading(false);
      } else {
        setResult(job);
        setTimeout(() => pollJobStatus(jobId), 2000);
      }
    } catch (err) {
      console.error(err);
      setError('Error checking import status.');
      setIsUploading(false);
    }
  };

  const handleClose = () => {
    if (result && result.created > 0) {
      onSuccess();
    }
    onClose();
  };

  return (
    <AnimatePresence>
      <motion.div
        className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-gray-900/50 backdrop-blur-sm"
        variants={modalOverlayVariants}
        initial="hidden"
        animate="visible"
        exit="hidden"
        onClick={handleClose}
      >
        <motion.div
          className="bg-white rounded-2xl shadow-xl w-full max-w-lg overflow-hidden flex flex-col"
          variants={modalContentVariants}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Header */}
          <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between bg-gray-50/50">
            <h2 className="text-xl font-bold text-gray-900">Import Bank Statement</h2>
            <button
              onClick={handleClose}
              className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-full transition-colors"
              disabled={isUploading}
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Body */}
          <div className="p-6 overflow-y-auto max-h-[80vh]">
            {result ? (
              <div className="flex flex-col items-center justify-center py-6 text-center">
                {['COMPLETED', 'PARTIAL_FAILURE'].includes(result.status) ? (
                  <div className="w-16 h-16 bg-green-100 text-green-600 rounded-full flex items-center justify-center mb-4">
                    <CheckCircle2 className="w-8 h-8" />
                  </div>
                ) : result.status === 'FAILED' ? (
                  <div className="w-16 h-16 bg-red-100 text-red-600 rounded-full flex items-center justify-center mb-4">
                    <AlertCircle className="w-8 h-8" />
                  </div>
                ) : (
                  <div className="w-16 h-16 bg-blue-100 text-blue-600 rounded-full flex items-center justify-center mb-4">
                    <RefreshCw className="w-8 h-8 animate-spin" />
                  </div>
                )}
                <h3 className="text-xl font-bold text-gray-900 mb-2">
                  {result.status === 'COMPLETED' ? 'Statement Imported Successfully' :
                   result.status === 'PARTIAL_FAILURE' ? 'Statement Imported with Errors' :
                   result.status === 'FAILED' ? 'Import Failed' :
                   result.status === 'PROCESSING' ? 'Processing Statement...' : 'Queued...'}
                </h3>
                
                <div className="w-full bg-gray-50 rounded-xl p-4 mt-6 space-y-3 text-sm text-left">
                  <div className="flex justify-between items-center pb-2 border-b border-gray-200">
                    <span className="text-gray-600">Total Rows Evaluated</span>
                    <span className="font-semibold text-gray-900">{result.total_rows}</span>
                  </div>
                  <div className="flex justify-between items-center pb-2 border-b border-gray-200">
                    <span className="text-gray-600">Payments Imported</span>
                    <span className="font-semibold text-green-600">{result.created}</span>
                  </div>
                  <div className="flex justify-between items-center pb-2 border-b border-gray-200">
                    <span className="text-gray-600">Debits Skipped</span>
                    <span className="font-semibold text-gray-900">{result.debits_skipped}</span>
                  </div>
                  <div className="flex justify-between items-center pb-2 border-b border-gray-200">
                    <span className="text-gray-600">Duplicates Ignored</span>
                    <span className="font-semibold text-orange-500">{result.duplicates}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-gray-600">Failed Rows</span>
                    <span className="font-semibold text-red-500">{result.failed}</span>
                  </div>
                </div>
                
                {result.errors && result.errors.length > 0 && (
                  <div className="w-full mt-4 bg-red-50 p-3 rounded-lg text-left">
                     <p className="text-sm font-medium text-red-800 mb-1">Row Errors:</p>
                     <ul className="text-xs text-red-600 list-disc pl-4 space-y-1 max-h-24 overflow-y-auto">
                        {result.errors.map((err, i) => (
                           <li key={i}>{err.row ? `Row ${err.row}: ` : ''}{err.error}</li>
                        ))}
                     </ul>
                  </div>
                )}
                
                {['COMPLETED', 'PARTIAL_FAILURE', 'FAILED'].includes(result.status) && (
                  <button
                    onClick={handleClose}
                    className="mt-8 w-full bg-indigo-600 text-white py-2.5 rounded-xl font-medium hover:bg-indigo-700 transition-colors"
                  >
                    Close
                  </button>
                )}
              </div>
            ) : (
              <div className="space-y-6">
                
                {error && (
                  <div className="p-4 bg-red-50 border border-red-200 rounded-xl flex items-start gap-3">
                    <AlertCircle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
                    <p className="text-sm text-red-800 font-medium">{error}</p>
                  </div>
                )}

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Bank Provider Format
                  </label>
                  <select
                    value={provider}
                    onChange={(e) => setProvider(e.target.value)}
                    className="w-full px-4 py-2 border border-gray-300 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none text-sm text-gray-900"
                    disabled={isUploading}
                  >
                    {PROVIDERS.map(p => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Statement File (.csv)
                  </label>
                  
                  <div 
                    className={`mt-1 border-2 border-dashed rounded-xl p-8 flex flex-col items-center justify-center transition-colors cursor-pointer
                      ${isDragging ? 'border-indigo-500 bg-indigo-50' : 'border-gray-300 bg-gray-50 hover:bg-gray-100'}
                      ${isUploading ? 'opacity-50 pointer-events-none' : ''}
                    `}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <input
                      type="file"
                      ref={fileInputRef}
                      className="hidden"
                      accept=".csv"
                      onChange={handleFileChange}
                      disabled={isUploading}
                    />
                    
                    {file ? (
                      <div className="flex flex-col items-center text-center">
                        <FileText className="w-10 h-10 text-indigo-500 mb-3" />
                        <p className="text-sm font-medium text-gray-900">{file.name}</p>
                        <p className="text-xs text-gray-500 mt-1">{(file.size / 1024).toFixed(1)} KB</p>
                        <button 
                           onClick={(e) => { e.stopPropagation(); setFile(null); }}
                           className="mt-3 text-xs text-red-600 hover:text-red-800 font-medium"
                        >
                          Remove file
                        </button>
                      </div>
                    ) : (
                      <div className="flex flex-col items-center text-center">
                        <UploadCloud className="w-10 h-10 text-gray-400 mb-3" />
                        <p className="text-sm font-medium text-gray-900">Drag & drop CSV here</p>
                        <p className="text-xs text-gray-500 mt-1">or click to choose file</p>
                        <p className="text-[10px] text-gray-400 mt-4 uppercase tracking-wider">Max size 5MB</p>
                      </div>
                    )}
                  </div>
                </div>

                <div className="pt-4 flex gap-3">
                  <button
                    onClick={onClose}
                    className="flex-1 px-4 py-2.5 border border-gray-300 text-gray-700 rounded-xl font-medium text-sm hover:bg-gray-50 transition-colors"
                    disabled={isUploading}
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleImport}
                    disabled={!file || isUploading}
                    className="flex-1 bg-indigo-600 text-white px-4 py-2.5 rounded-xl font-medium text-sm hover:bg-indigo-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                  >
                    {isUploading ? (
                      <>
                        <RefreshCw className="w-4 h-4 animate-spin" />
                        Importing...
                      </>
                    ) : (
                      'Import Statement'
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
