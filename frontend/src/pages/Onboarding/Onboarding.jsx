import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
    faArrowLeft, faArrowRight, faBook, faCheck, faComments, faGraduationCap,
    faLayerGroup, faMagnifyingGlass, faPenToSquare, faSchool, faUserGraduate,
} from '@fortawesome/free-solid-svg-icons';
import { useAuth } from '../../context/AuthContext';
import { PROGRAMMES, UNIVERSITIES, academicYear } from '../../data/studyOptions';
import './Onboarding.css';

const LEVELS = [
    { value: 'high_school', icon: faSchool, title: 'High school', text: 'Preparing for WASSCE and beyond' },
    { value: 'undergraduate', icon: faGraduationCap, title: 'University', text: 'Working towards a first degree' },
    { value: 'postgraduate', icon: faUserGraduate, title: 'Postgraduate', text: "Master's, PhD or a professional course" },
];

const NEXT_MOVES = [
    { path: '/quiz/create', icon: faPenToSquare, title: 'Take a quiz', text: 'Turn your notes into questions' },
    { path: '/ai-tutor', icon: faComments, title: 'Ask Socrates', text: 'Work through something tricky' },
    { path: '/flashcards/create', icon: faLayerGroup, title: 'Make flashcards', text: 'Remember it until exam day' },
];

/** A searchable list; whatever is typed can be used if it isn't listed. */
const Picker = ({ groups, value, onPick, placeholder }) => {
    const [query, setQuery] = useState('');
    const typed = query.trim();
    const matches = Object.entries(groups)
        .map(([group, names]) => [group, names.filter((n) => n.toLowerCase().includes(typed.toLowerCase()))])
        .filter(([, names]) => names.length);
    const listed = Object.values(groups).flat();
    const custom = value && !listed.includes(value) ? value : '';
    const offer = typed && !listed.some((n) => n.toLowerCase() === typed.toLowerCase()) ? typed : custom;

    const option = (name, label = name) => (
        <button type="button" key={label} aria-pressed={value === name}
            className={`ob-option ${value === name ? 'is-selected' : ''}`} onClick={() => onPick(name)}>
            <span>{label}</span>
            {value === name && <FontAwesomeIcon icon={faCheck} />}
        </button>
    );

    return (
        <div className="ob-picker">
            <label className="ob-search">
                <FontAwesomeIcon icon={faMagnifyingGlass} />
                <input type="text" value={query} maxLength={150} placeholder={placeholder}
                    aria-label={placeholder} onChange={(e) => setQuery(e.target.value)} />
            </label>
            <div className="ob-options">
                {offer && option(offer, `Use “${offer}”`)}
                {matches.map(([group, names]) => (
                    <div key={group}>
                        {group && <p className="ob-group">{group}</p>}
                        {names.map((name) => option(name))}
                    </div>
                ))}
            </div>
        </div>
    );
};

const Onboarding = () => {
    const navigate = useNavigate();
    const location = useLocation();
    const { user, saveStudyProfile } = useAuth();
    // Fixed on arrival: saving changes the user while this page is still open.
    const [askUsername] = useState(() => user?.needs_onboarding && user?.has_password === false);
    const [username, setUsername] = useState(user?.username || '');
    const [level, setLevel] = useState('');
    const [yearLevel, setYearLevel] = useState(null);
    const [chosenYear, setChosenYear] = useState(null);
    const [university, setUniversity] = useState('');
    const [programme, setProgramme] = useState('');
    const [step, setStep] = useState(0);
    const [done, setDone] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState('');

    const steps = level === 'high_school' ? ['You'] : ['You', 'University', 'Programme'];
    const last = step === steps.length - 1;
    const firstYear = academicYear() + 1;
    // Until they pick one, assume a four-year programme.
    const graduationYear = chosenYear || firstYear + Math.max(4 - (yearLevel || 100) / 100, 0);

    const ready = [
        level && (level !== 'undergraduate' || yearLevel) && (!askUsername || username.trim().length >= 3),
        university,
        programme,
    ][step];

    const leave = () => navigate(location.state?.from || '/dashboard', { replace: true });

    const skip = async () => {
        try {
            await saveStudyProfile({ skip: true });
            leave();
        } catch {
            setError('Could not skip just now. Please try again.');
        }
    };

    const next = async (e) => {
        e.preventDefault();
        if (!ready || saving) return;
        setError('');
        if (!last) {
            setStep(step + 1);
            return;
        }
        setSaving(true);
        try {
            await saveStudyProfile({
                ...(askUsername && { username: username.trim() }),
                study_level: level,
                ...(level === 'undergraduate' && { year_level: yearLevel, graduation_year: graduationYear }),
                university,
                programme,
            });
            setDone(true);
        } catch (err) {
            const message = typeof err === 'string' ? err : 'Could not save your details.';
            setError(message);
            if (/username/i.test(message)) setStep(0);
        } finally {
            setSaving(false);
        }
    };

    const chip = (selected, label, onClick) => (
        <button type="button" key={label} aria-pressed={selected}
            className={`ob-chip ${selected ? 'is-selected' : ''}`} onClick={onClick}>
            {label}
        </button>
    );

    return (
        <main className="ob">
            <header className="ob-top">
                <span className="ob-logo"><img src="/assets/logo-blue.png" alt="" />Ocasia</span>
                {!done && (
                    <ol className="ob-steps">
                        {steps.map((name, i) => (
                            <li key={name} className={i === step ? 'is-current' : i < step ? 'is-done' : ''}>
                                <b>{i < step ? <FontAwesomeIcon icon={faCheck} /> : i + 1}</b>
                                <span>{name}</span>
                            </li>
                        ))}
                    </ol>
                )}
                {!done && <button type="button" className="ob-skip" onClick={skip}>Skip for now</button>}
            </header>

            {done ? (
                <section className="ob-body" key="done">
                    <div className="ob-badge"><FontAwesomeIcon icon={faBook} /></div>
                    <h1>You're all set, {user?.username}</h1>
                    <p className="ob-lead">Where would you like to start?</p>
                    <div className="ob-cards">
                        {NEXT_MOVES.map(({ path, icon, title, text }) => (
                            <button type="button" className="ob-card" key={path} onClick={() => navigate(path)}>
                                <i><FontAwesomeIcon icon={icon} /></i>
                                <strong>{title}</strong>
                                <span>{text}</span>
                            </button>
                        ))}
                    </div>
                    <button type="button" className="ob-primary" onClick={leave}>
                        Go to dashboard <FontAwesomeIcon icon={faArrowRight} />
                    </button>
                </section>
            ) : (
                <form className="ob-form" onSubmit={next}>
                    <section className="ob-body" key={step}>
                        {step === 0 && (
                            <>
                                <h1>Where are you in your studies?</h1>
                                <p className="ob-lead">We'll shape Ocasia around it.</p>
                                <div className="ob-cards">
                                    {LEVELS.map(({ value, icon, title, text }) => (
                                        <button type="button" key={value} aria-pressed={level === value}
                                            className={`ob-card ${level === value ? 'is-selected' : ''}`}
                                            onClick={() => setLevel(value)}>
                                            <i><FontAwesomeIcon icon={icon} /></i>
                                            <strong>{title}</strong>
                                            <span>{text}</span>
                                        </button>
                                    ))}
                                </div>
                                {level === 'undergraduate' && (
                                    <div className="ob-detail">
                                        <h2>Your level</h2>
                                        <div className="ob-chips">
                                            {[100, 200, 300, 400, 500, 600].map((n) =>
                                                chip(yearLevel === n, n, () => { setYearLevel(n); setChosenYear(null); }))}
                                        </div>
                                        <h2>Graduating in</h2>
                                        <div className="ob-chips">
                                            {[0, 1, 2, 3, 4, 5, 6].map((n) =>
                                                chip(graduationYear === firstYear + n, firstYear + n,
                                                    () => setChosenYear(firstYear + n)))}
                                        </div>
                                    </div>
                                )}
                                {askUsername && (
                                    <div className="ob-detail">
                                        <h2><label htmlFor="ob-username">Pick a username</label></h2>
                                        <input id="ob-username" className="ob-input" type="text" value={username}
                                            maxLength={50} onChange={(e) => setUsername(e.target.value)} />
                                    </div>
                                )}
                            </>
                        )}
                        {step === 1 && (
                            <>
                                <h1>Which university?</h1>
                                <p className="ob-lead">Soon, this is how you'll find your coursemates.</p>
                                <Picker groups={UNIVERSITIES} value={university} onPick={setUniversity}
                                    placeholder="Search universities" />
                            </>
                        )}
                        {step === 2 && (
                            <>
                                <h1>What are you studying?</h1>
                                <p className="ob-lead">Pick your programme, or type it if it's missing.</p>
                                <Picker groups={{ '': PROGRAMMES }} value={programme} onPick={setProgramme}
                                    placeholder="Search programmes" />
                            </>
                        )}
                        {error && <p className="ob-error" role="alert">{error}</p>}
                    </section>

                    <footer className="ob-bottom">
                        {step > 0 ? (
                            <button type="button" className="ob-back" onClick={() => setStep(step - 1)}>
                                <FontAwesomeIcon icon={faArrowLeft} /> Back
                            </button>
                        ) : <span />}
                        <small>You can change this later in your profile.</small>
                        <button type="submit" className="ob-primary" disabled={!ready || saving}>
                            {saving ? 'Saving…' : last ? 'Finish' : 'Continue'}
                            <FontAwesomeIcon icon={faArrowRight} />
                        </button>
                    </footer>
                </form>
            )}
        </main>
    );
};

export default Onboarding;
