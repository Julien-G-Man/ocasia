import React from 'react';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faMedal } from '@fortawesome/free-solid-svg-icons';

const COLOURS = { 1: '#d97706', 2: '#64748b', 3: '#a16207' };

/** A gold, silver or bronze medal for the top three; the number for everyone else. */
const Medal = ({ rank }) => (COLOURS[rank]
    ? <FontAwesomeIcon icon={faMedal} style={{ color: COLOURS[rank] }} title={`Rank ${rank}`} />
    : `#${rank}`);

export default Medal;
