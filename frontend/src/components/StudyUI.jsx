// Pieces shared by the quiz and flashcard pages.
import React, { useState } from 'react';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faCloudArrowUp, faWandMagicSparkles } from '@fortawesome/free-solid-svg-icons';
import './StudyUI.css';

/** A row of choices where one is picked. `options` are [value, label, icon?]. */
// A starting topic from a file's name; the user can change it.
export const topicFromFile = (name) => name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim().slice(0, 200);

export const Segmented = ({ label, options, value, onChange }) => (
    <div className="st-segmented" role="group" aria-label={label}>
        {options.map(([option, text, icon]) => (
            <button type="button" key={option} aria-pressed={value === option} onClick={() => onChange(option)}>
                {icon && <FontAwesomeIcon icon={icon} />} {text}
            </button>
        ))}
    </div>
);

export const DropZone = ({ inputRef, accept, onFile, hint, fileName, busy }) => {
    const [over, setOver] = useState(false);
    return (
        <label className={`st-drop ${over ? 'is-over' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setOver(true); }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); setOver(false); onFile(e.dataTransfer.files?.[0]); }}>
            <i><FontAwesomeIcon icon={faCloudArrowUp} /></i>
            <strong>{busy ? 'Reading your file…' : 'Drop a file here, or click to choose'}</strong>
            <span>{fileName || hint}</span>
            <input ref={inputRef} type="file" accept={accept} disabled={busy}
                onChange={(e) => onFile(e.target.files?.[0])} />
        </label>
    );
};

/** Covers the page while the AI or a file is being worked on. */
export const Working = ({ message }) => (
    <div className="st-working" role="status" aria-live="polite">
        <i><FontAwesomeIcon icon={faWandMagicSparkles} /></i>
        <p>{message}</p>
    </div>
);
