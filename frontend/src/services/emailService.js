import emailjs from "@emailjs/browser";

const PUBLIC_KEY        = import.meta.env.VITE_EMAILJS_PUBLIC_KEY;
const SERVICE_ID        = import.meta.env.VITE_EMAILJS_SERVICE_ID;
const TEMPLATE_WELCOME  = import.meta.env.VITE_EMAILJS_TEMPLATE_WELCOME;
const TEMPLATE_CONTACT  = import.meta.env.VITE_EMAILJS_TEMPLATE_CONTACT;

/**
 * Send a welcome email to a user who signed up via Google OAuth.
 * (Google users skip email verification, so this is their first email from us.)
 *
 * @param {object} params
 * @param {string} params.toEmail  - Recipient email address
 * @param {string} params.userName - Display name or username
 */
export const sendWelcomeEmail = ({ toEmail, userName }) => {
  if (!PUBLIC_KEY || !SERVICE_ID || !TEMPLATE_WELCOME) {
    console.warn("[emailService] EmailJS not configured — skipping welcome email.");
    return Promise.resolve();
  }

  return emailjs.send(
    SERVICE_ID,
    TEMPLATE_WELCOME,
    {
      to_email:  toEmail,
      user_name: userName,
    },
    PUBLIC_KEY
  );
};

/**
 * Email a contact form message to us. The recipient is fixed in the EmailJS
 * template, so the public key can't be used to send this to anyone else.
 * Rejects if it could not be sent, so the caller can try another way.
 *
 * @param {object} message - { name, email, title, message }
 */
export const sendContactEmail = ({ name, email, title, message }) => {
  if (!PUBLIC_KEY || !SERVICE_ID || !TEMPLATE_CONTACT) {
    return Promise.reject(new Error("EmailJS contact template not configured"));
  }

  return emailjs.send(SERVICE_ID, TEMPLATE_CONTACT, { name, email, title, message }, PUBLIC_KEY);
};
