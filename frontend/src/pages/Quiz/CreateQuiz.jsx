import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import AppShell from '../../components/AppShell/AppShell';
import { useAuth } from '../../context/AuthContext';
import djangoApi, { AI_REQUEST } from '../../services/api';
import { DropZone, Segmented, Working, topicFromFile } from '../../components/StudyUI';
import '../Dashboards/Dashboard.css';
import { faCloudUploadAlt, faKeyboard, faPlay } from '@fortawesome/free-solid-svg-icons';

// Matches MAX_STUDY_CHARS in the backend's quiz service.
const QUIZ_STUDY_CHARS = 16000;

// The length the server will see: mirrors normalize_study_text in quiz/services.py.
const studyLength = (text) => [...text
    .normalize('NFKC')
    .replace(/[\u00ad\ufeff\u200b]/g, '')
    .replace(/\u00d7/g, ' x ')
    .replace(/\u00f7/g, ' / ')
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim()].length;

const CreateQuiz = () => {
    const navigate  = useNavigate();
    const location  = useLocation();
    const { isAuthenticated, isLoading } = useAuth();

    // Pre-fill from Materials "Use for Quiz" navigation or weak-area "Practice" link
    const prefill = location.state || {};
    const searchParams = new URLSearchParams(location.search);
    const subjectParam = searchParams.get('subject') || '';

    // --- State Variables ---
    const [activeTab, setActiveTab]     = useState(prefill.studyText ? 'textContent' : 'fileContent');
    const [subject, setSubject]         = useState(prefill.subject || subjectParam);
    const [customSubject, setCustomSubject] = useState('');
    const [isOtherSelected, setIsOtherSelected] = useState(false);
    const [studyText, setStudyText]     = useState(prefill.studyText || '');
    const [numMcq, setNumMcq]           = useState(7);
    const [numShort, setNumShort]       = useState(3);
    const [quizTime, setQuizTime]       = useState(10);
    const [difficulty, setDifficulty]   = useState('medium');

    const [youtubeUrl, setYoutubeUrl]   = useState('');
    const [youtubeLoaded, setYoutubeLoaded] = useState(null); // { title, video_id }

    const [isExtracting, setIsExtracting] = useState(false);
    const [isGenerating, setIsGenerating] = useState(false);
    const [fileNameDisplay, setFileNameDisplay] = useState('');
    const [sourceFilename, setSourceFilename] = useState(prefill.sourceTitle || '');
    const [errorMessages, setErrorMessages] = useState([]);
    const [toast, setToast] = useState({ message: '', type: '', visible: false });
    const studyChars = studyLength(studyText);
    const isProcessing = isExtracting || isGenerating;
    const processingMessage = isExtracting
        ? (activeTab === 'youtubeContent' ? 'Fetching YouTube transcript...' : 'Extracting text from file...')
        : 'Generating your quiz with AI...';

    const fileInputRef = useRef(null);
    // Set once the user picks or types a subject, so a file name does not replace it.
    const topicIsOwn = useRef(Boolean(prefill.subject || subjectParam));
    const customIsOwn = useRef(false); // typed, so it stays the user's when "Other" is picked again

    useEffect(() => {
        if (!isLoading && !isAuthenticated) navigate('/auth/login');
    }, [isLoading, isAuthenticated, navigate]);

    // --- Helpers ---
    const showToast = useCallback((message, type = 'info') => {
        setToast({ message, type, visible: true });
    }, []);

    useEffect(() => {
        if (toast.visible) {
            const timer = setTimeout(() => setToast(prev => ({ ...prev, visible: false })), 5000);
            return () => clearTimeout(timer);
        }
    }, [toast.visible]);

    // Show banner if pre-filled from a material
    useEffect(() => {
        if (prefill.studyText && prefill.sourceTitle) {
            showToast(`Loaded: "${prefill.sourceTitle}"`, 'success');
        }
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const handleSubjectChange = (e) => {
        const val = e.target.value;
        topicIsOwn.current = val === 'Other' ? customIsOwn.current : val !== '';
        setSubject(val);
        setIsOtherSelected(val === 'Other');
    };

    const handleYoutubeLoad = async () => {
        if (!youtubeUrl.trim()) {
            showToast('Paste a YouTube URL first', 'error');
            return;
        }
        setIsExtracting(true);
        setYoutubeLoaded(null);
        try {
            const response = await djangoApi.post('/quiz/extract-youtube/', { url: youtubeUrl.trim() });
            const { text, title, video_id } = response.data;
            setStudyText(text);
            setSourceFilename(title);
            setYoutubeLoaded({ title, video_id });
            showToast(`Transcript loaded: "${title}"`, 'success');
        } catch (err) {
            showToast(err.response?.data?.error || 'Failed to load transcript', 'error');
        } finally {
            setIsExtracting(false);
        }
    };

    const handleFileChange = async (file) => {
        if (!file) return;

        const fileName = file.name;
        setSourceFilename(fileName);
        setFileNameDisplay(`Selected: ${fileName} (${(file.size / 1024 / 1024).toFixed(2)} MB)`);
        setIsExtracting(true);

        const formData = new FormData();
        formData.append('slide_file', file);

        try {
            const response = await djangoApi.post('/quiz/ajax-extract-text/', formData, {
                headers: { 'Content-Type': 'multipart/form-data' },
            });
            if (response.data.text) {
                setStudyText(response.data.text);
                setActiveTab('textContent');
                if (!topicIsOwn.current) {
                    setSubject('Other');
                    setIsOtherSelected(true);
                    customIsOwn.current = false;
                    setCustomSubject(topicFromFile(fileName));
                }
                showToast('Text extracted successfully!', 'success');
            }
        } catch {
            showToast('Failed to extract text.', 'error');
        } finally {
            setIsExtracting(false);
        }
    };

    const validateForm = () => {
        const errors = [];
        const finalSubject = isOtherSelected ? customSubject.trim() : subject;
        if (!finalSubject) errors.push('Please select or enter a subject');
        if (activeTab === 'textContent' || activeTab === 'youtubeContent') {
            if (studyText.trim().length < 30) errors.push(
                activeTab === 'youtubeContent'
                    ? 'Please load a YouTube transcript first'
                    : 'Please enter at least 30 characters of text'
            );
            if (studyText.length > 50000) errors.push('Text is too long (max 50,000)');
        } else {
            if (!fileInputRef.current?.files.length) errors.push('Please upload a file');
        }
        if (numMcq <= 0 && numShort <= 0) errors.push('Select at least one question type');
        if (numMcq > 30)  errors.push('Maximum MCQ is 30');
        if (numShort > 10) errors.push('Maximum Short Answer is 10');
        setErrorMessages(errors);
        return errors.length === 0;
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!validateForm()) return;

        const finalSubject = isOtherSelected ? customSubject.trim() : subject;
        if (!finalSubject) { setErrorMessages(['Please select a subject']); return; }

        setIsGenerating(true);
        try {
            // Always use the current in-memory filename to avoid stale session values.
            const currentSourceFilename = sourceFilename || prefill.sourceTitle || '';
            
            const sourceType = activeTab === 'youtubeContent' ? 'youtube'
                : activeTab === 'fileContent' ? 'file'
                : 'text';

            const response = await djangoApi.post('/quiz/generate/', {
                subject: finalSubject,
                extractedText: studyText,
                num_mcq: numMcq,
                num_short: numShort,
                quiz_time: quizTime,
                difficulty,
                source_filename: currentSourceFilename,
                source_type: sourceType,
            }, AI_REQUEST);
            
            navigate('/quiz/play', { state: { quizData: response.data } });
        } catch (err) {
            showToast(err.response?.data?.error || 'Generation failed', 'error');
            setIsGenerating(false);
        }
    };

    const handleClear = () => {
        if (window.confirm('Clear all fields?')) {
            topicIsOwn.current = false;
            customIsOwn.current = false;
            setSubject(''); setCustomSubject(''); setIsOtherSelected(false);
            setStudyText(''); setFileNameDisplay('');
            setSourceFilename('');
            setYoutubeUrl(''); setYoutubeLoaded(null);
            setNumMcq(7); setNumShort(3); setQuizTime(10);
            setErrorMessages([]);
            if (fileInputRef.current) fileInputRef.current.value = '';
            showToast('Form cleared', 'info');
        }
    };

    return (
        <AppShell>
            {isProcessing && <Working message={processingMessage} />}
            <main className="db-main">
                <div className="st-col">
                    <header className="st-head">
                        <div>
                            <h1>Create a quiz</h1>
                            <p>From a file, a YouTube video or your own notes.</p>
                        </div>
                    </header>

                    <form onSubmit={handleSubmit} noValidate>
                        <section className="st-card">
                            <h2>Study material</h2>
                            <Segmented label="Material source" value={activeTab} onChange={setActiveTab} options={[
                                ['fileContent', 'File', faCloudUploadAlt],
                                ['youtubeContent', 'YouTube', faPlay],
                                ['textContent', 'Text', faKeyboard],
                            ]} />

                            {activeTab === 'fileContent' && (
                                <div>
                                    <DropZone inputRef={fileInputRef} accept=".pdf,.docx,.ppt,.pptx,.txt"
                                        onFile={handleFileChange} busy={isExtracting}
                                        fileName={fileNameDisplay} hint="PDF, DOCX, PPT, PPTX or TXT" />
                                </div>
                            )}

                            {activeTab === 'textContent' && (
                                <div>
                                    <textarea className="st-input is-tall" aria-label="Study text"
                                        placeholder="Paste your notes here…" value={studyText}
                                        onChange={e => setStudyText(e.target.value)} />
                                    <div className="st-muted">{studyText.length.toLocaleString()} / 50,000 characters</div>
                                </div>
                            )}

                            {activeTab === 'youtubeContent' && (
                                <div>
                                    <div className="st-row" style={{ flexWrap: 'nowrap' }}>
                                        <input type="url" className="st-input" aria-label="YouTube link"
                                            placeholder="https://www.youtube.com/watch?v=…" value={youtubeUrl}
                                            onChange={e => { setYoutubeUrl(e.target.value); setYoutubeLoaded(null); }}
                                            onKeyDown={e => e.key === 'Enter' && (e.preventDefault(), handleYoutubeLoad())}
                                            disabled={isExtracting} />
                                        <button type="button" className="st-btn" onClick={handleYoutubeLoad}
                                            disabled={isExtracting || !youtubeUrl.trim()}>
                                            Load
                                        </button>
                                    </div>
                                    {youtubeLoaded ? (
                                        <div className="st-field">
                                            <iframe className="st-video" title={youtubeLoaded.title}
                                                src={`https://www.youtube.com/embed/${youtubeLoaded.video_id}`}
                                                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                                                allowFullScreen />
                                            <span>{youtubeLoaded.title}</span>
                                        </div>
                                    ) : (
                                        <p className="st-muted">Use a video with captions. Its transcript becomes the study material.</p>
                                    )}
                                </div>
                            )}

                            {studyChars > QUIZ_STUDY_CHARS && (
                                <p className="st-alert is-info">
                                    Your material is long: the quiz is built from the first {QUIZ_STUDY_CHARS.toLocaleString()} of its {studyChars.toLocaleString()} characters.
                                    To cover the rest, paste it as a separate quiz.
                                </p>
                            )}
                        </section>

                        <section className="st-card">
                            <h2>Your quiz</h2>
                            <label className="st-field">
                                <span>Subject</span>
                                <select className="st-input" value={subject} onChange={handleSubjectChange}>
                                    <option value="" disabled>Select a subject</option>
                                    {['Mathematics', 'Computer Science', 'Engineering', 'Biology', 'Chemistry',
                                        'Physics', 'English', 'History', 'Geography', 'Economics']
                                        .map((name) => <option key={name} value={name}>{name}</option>)}
                                    <option value="Other">Other (type your own)</option>
                                </select>
                            </label>
                            {isOtherSelected && (
                                <input type="text" className="st-input" style={{ marginTop: 10 }} autoFocus
                                    aria-label="Your subject" placeholder="e.g. Quantum mechanics"
                                    value={customSubject} onChange={e => { topicIsOwn.current = customIsOwn.current = e.target.value !== ''; setCustomSubject(e.target.value); }} />
                            )}

                            <div className="st-grid" style={{ marginTop: 18 }}>
                                <label className="st-field">
                                    <span>Multiple choice</span>
                                    <input type="number" className="st-input" value={numMcq} min="0" max="30"
                                        onChange={e => setNumMcq(e.target.value)} />
                                </label>
                                <label className="st-field">
                                    <span>Short answer</span>
                                    <input type="number" className="st-input" value={numShort} min="0" max="10"
                                        onChange={e => setNumShort(e.target.value)} />
                                </label>
                                <label className="st-field">
                                    <span>Minutes</span>
                                    <input type="number" className="st-input" value={quizTime} min="1" max="120"
                                        onChange={e => setQuizTime(Math.max(1, parseInt(e.target.value, 10) || 10))} />
                                </label>
                            </div>

                            <div className="st-field">
                                <span>Difficulty</span>
                                <Segmented label="Difficulty" value={difficulty} onChange={setDifficulty} options={[
                                    ['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard'], ['random', 'Random'],
                                ]} />
                            </div>
                        </section>

                        {errorMessages.map((msg) => <div key={msg} className="st-alert" role="alert">{msg}</div>)}

                        <button type="submit" className="st-btn is-primary is-big" disabled={isProcessing}>
                            Generate quiz
                        </button>
                        <button type="button" className="st-link" onClick={handleClear}>Clear everything</button>
                    </form>
                </div>
            </main>
            {toast.visible && <div className={`st-toast ${toast.type}`} role="status">{toast.message}</div>}
        </AppShell>
    );
};

export default CreateQuiz;