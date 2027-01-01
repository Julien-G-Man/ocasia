import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { OTHER, PROGRAMMES, UNIVERSITIES, academicYear } from '../data/studyOptions';
import '../pages/Dashboards/dashboard-shared.css';

const ALL_UNIVERSITIES = Object.values(UNIVERSITIES).flat();

// A saved value that isn't in the list was typed under "Other".
const toChoice = (value, list) => {
    if (!value) return { choice: '', custom: '' };
    return list.includes(value) ? { choice: value, custom: '' } : { choice: OTHER, custom: value };
};

const Choice = ({ id, label, value, onChange, children }) => (
    <div className="db-field">
        <label htmlFor={id}>{label}</label>
        <select id={id} value={value} onChange={(e) => onChange(e.target.value)} required>
            <option value="" disabled>Select…</option>
            {children}
            <option value={OTHER}>{OTHER}</option>
        </select>
    </div>
);

const Custom = ({ id, label, value, onChange }) => (
    <div className="db-field">
        <label htmlFor={id}>{label}</label>
        <input id={id} type="text" value={value} maxLength={150} onChange={(e) => onChange(e.target.value)} required />
    </div>
);

const StudyProfileForm = ({ onSaved }) => {
    const { user, saveStudyProfile } = useAuth();
    const [level, setLevel] = useState(
        user?.study_level === 'undergraduate' ? String(user.year_level) : user?.study_level || ''
    );
    const [university, setUniversity] = useState(() => toChoice(user?.university, ALL_UNIVERSITIES));
    const [programme, setProgramme] = useState(() => toChoice(user?.programme, PROGRAMMES));
    const [chosenYear, setChosenYear] = useState(user?.graduation_year ? String(user.graduation_year) : '');
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState('');

    const inUniversity = level !== '' && level !== 'high_school';
    const undergraduate = Number(level) > 0;
    // Until they pick one, assume a four-year programme.
    const firstYear = academicYear() + 1;
    const usualYear = firstYear + Math.max(4 - Number(level) / 100, 0);
    const graduationYear = chosenYear || String(usualYear);
    // Programmes run six years at most. A saved year stays listed after it has passed.
    const years = Array.from({ length: Math.max(7 - Number(level) / 100, 0) }, (_, n) => firstYear + n);
    if (chosenYear && !years.includes(Number(chosenYear))) years.unshift(Number(chosenYear));

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setSaving(true);
        const yearLevel = Number(level);
        try {
            await saveStudyProfile({
                study_level: yearLevel ? 'undergraduate' : level,
                ...(yearLevel && { year_level: yearLevel, graduation_year: Number(graduationYear) }),
                university: university.choice === OTHER ? university.custom : university.choice,
                programme: programme.choice === OTHER ? programme.custom : programme.choice,
            });
            onSaved?.();
        } catch (err) {
            setError(typeof err === 'string' ? err : 'Could not save your details.');
        } finally {
            setSaving(false);
        }
    };

    return (
        <form className="db-form" onSubmit={handleSubmit}>
            {inUniversity && (
                <>
                    <Choice id="study-programme" label="Programme" value={programme.choice}
                        onChange={(choice) => setProgramme((p) => ({ ...p, choice }))}>
                        {PROGRAMMES.map((name) => <option key={name} value={name}>{name}</option>)}
                    </Choice>
                    {programme.choice === OTHER && (
                        <Custom id="study-programme-other" label="Programme name" value={programme.custom}
                            onChange={(custom) => setProgramme((p) => ({ ...p, custom }))} />
                    )}
                </>
            )}
            <div className="db-field">
                <label htmlFor="study-level">Level</label>
                <select id="study-level" value={level} required
                    onChange={(e) => { setLevel(e.target.value); setChosenYear(''); }}>
                    <option value="" disabled>Select…</option>
                    <option value="high_school">High school</option>
                    {[100, 200, 300, 400, 500, 600].map((n) => (
                        <option key={n} value={String(n)}>Level {n}</option>
                    ))}
                    <option value="postgraduate">Postgraduate</option>
                </select>
            </div>

            {undergraduate && (
                <div className="db-field">
                    <label htmlFor="study-graduation">Graduation year</label>
                    <select id="study-graduation" value={graduationYear} onChange={(e) => setChosenYear(e.target.value)}>
                        {years.map((year) => <option key={year} value={String(year)}>{year}</option>)}
                    </select>
                </div>
            )}

            {inUniversity && (
                <>
                    <Choice id="study-university" label="University" value={university.choice}
                        onChange={(choice) => setUniversity((u) => ({ ...u, choice }))}>
                        {Object.entries(UNIVERSITIES).map(([country, names]) => (
                            <optgroup key={country} label={country}>
                                {names.map((name) => <option key={name} value={name}>{name}</option>)}
                            </optgroup>
                        ))}
                    </Choice>
                    {university.choice === OTHER && (
                        <Custom id="study-university-other" label="University name" value={university.custom}
                            onChange={(custom) => setUniversity((u) => ({ ...u, custom }))} />
                    )}
                </>
            )}

            {error && <span className="db-feedback db-feedback-err" role="alert">{error}</span>}

            <div className="db-actions">
                <button type="submit" className="db-btn db-btn-primary" disabled={saving}>
                    {saving ? 'Saving…' : 'Save'}
                </button>
            </div>
        </form>
    );
};

export default StudyProfileForm;
