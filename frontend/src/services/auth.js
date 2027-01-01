// src/services/auth.js
import axios from "axios";

const API_URL = import.meta.env.VITE_DJANGO_API_URL;

if (!API_URL) {
  throw new Error("Missing VITE_DJANGO_API_URL in environment");
}

const authApi = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
  // withCredentials: true, // for cookies if using DRF auth
});

// Request interceptor: attach token if present
authApi.interceptors.request.use((config) => {
  const token = localStorage.getItem("auth_token");
  if (token) config.headers.Authorization = `Token ${token}`;
  return config;
});

// Centralized error parser
const parseError = (error) => {
  if (!error) return "An unknown error occurred.";
  const data = error.response?.data;
  if (data && typeof data === "object") {
    if (data.detail) return data.detail;
    if (data.non_field_errors?.[0]) return data.non_field_errors[0];
    if (data.message) return data.message;
    // Handle field-level validation errors (e.g. {email: [...], password: [...]})
    for (const msgs of Object.values(data)) {
      const msg = Array.isArray(msgs) ? msgs[0] : msgs;
      if (msg && typeof msg === "string") return msg;
    }
  }
  return error.message || "An unexpected error occurred.";
};

export const authService = {
  // ── Signup ────────────────────────────────────────────────────────────────
  signup: async (email, password, username) => {
    try {
      const response = await authApi.post("/auth/signup/", {
        email: email.trim().toLowerCase(),
        password,
        username: username.trim(),
      });
      const { token, user } = response.data;
      if (token) localStorage.setItem("auth_token", token);
      if (user) localStorage.setItem("user", JSON.stringify(user));
      return { token, user };
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Login ─────────────────────────────────────────────────────────────────
  login: async (identifier, password) => {
    try {
      const response = await authApi.post("/auth/login/", {
        identifier: identifier.trim().toLowerCase(),
        password,
      });
      const { token, user } = response.data;
      if (token) localStorage.setItem("auth_token", token);
      if (user) localStorage.setItem("user", JSON.stringify(user));
      return { token, user };
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Google OAuth ──────────────────────────────────────────────────────────
  googleAuth: async (googleToken) => {
    try {
      const response = await authApi.post("/auth/google/", {
        token: googleToken,
      });
      const { token, user, created } = response.data;
      if (token) localStorage.setItem("auth_token", token);
      if (user) localStorage.setItem("user", JSON.stringify(user));
      return { token, user, created };
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Logout ────────────────────────────────────────────────────────────────
  logout: async () => {
    try {
      await authApi.post("/auth/logout/");
    } catch (err) {
      console.error("Logout error:", parseError(err));
    } finally {
      localStorage.removeItem("auth_token");
      localStorage.removeItem("user");
    }
  },

  // ── Study details ──────────────────────────────────────────────────────────
  fetchMe: async () => {
    // The caller stores it, once it knows the reply is not out of date.
    const response = await authApi.get("/auth/me/");
    return response.data.user;
  },

  saveStudyProfile: async (details) => {
    try {
      const response = await authApi.post("/profile/study/", details);
      localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data.user;
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Email change ───────────────────────────────────────────────────────────────
  requestEmailChange: async (email, password) => {
    try {
      const response = await authApi.post("/profile/email/", { email, password });
      localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data.user;
    } catch (err) {
      throw parseError(err);
    }
  },

  cancelEmailChange: async () => {
    try {
      const response = await authApi.delete("/profile/email/");
      localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data.user;
    } catch (err) {
      throw parseError(err);
    }
  },

  resendEmailChange: async () => {
    try {
      await authApi.post("/profile/email/resend/");
    } catch (err) {
      throw parseError(err);
    }
  },

  confirmEmailChange: async (uid, token) => {
    try {
      const response = await authApi.post("/auth/confirm-email-change/", { uid, token });
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Email Verification ────────────────────────────────────────────────────
  verifyEmail: async (uid, token) => {
    try {
      const response = await authApi.post("/auth/verify-email/", { uid, token });
      if (response.data.user)
        localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  resendVerificationEmail: async () => {
    try {
      const response = await authApi.post("/auth/resend-verification/");
      return response.data; // { detail }
    } catch (err) {
      throw parseError(err);
    }
  },

  requestPasswordReset: async (email) => {
    try {
      const response = await authApi.post("/auth/request-password-reset/", {
        email: email.trim().toLowerCase(),
      });
      return response.data; // { detail }
    } catch (err) {
      throw parseError(err);
    }
  },

  confirmPasswordReset: async (uid, token, newPassword) => {
    try {
      const response = await authApi.post("/auth/confirm-password-reset/", {
        uid,
        token,
        new_password: newPassword,
      });
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Profile / Password ───────────────────────────────────────────────────
  updateProfile: async (username) => {
    try {
      const response = await authApi.post("/profile/update-profile/", {
        username: username.trim(),
      });
      if (response.data.user)
        localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  uploadProfileImage: async (file) => {
    try {
      const formData = new FormData();
      formData.append("profile_image", file);
      const response = await authApi.post("/profile/upload-profile-image/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      if (response.data.user)
        localStorage.setItem("user", JSON.stringify(response.data.user));
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  changePassword: async (old_password, new_password) => {
    try {
      const response = await authApi.post("/auth/change-password/", {
        old_password,
        new_password,
      });
      return response.data;
    } catch (err) {
      throw parseError(err);
    }
  },

  // ── Helpers ───────────────────────────────────────────────────────────────
  getCurrentUser: () => {
    const user = localStorage.getItem("user");
    return user ? JSON.parse(user) : null;
  },

  isAuthenticated: () => !!localStorage.getItem("auth_token"),

  getUserRole: () => {
    const user = localStorage.getItem("user");
    if (!user) return null;
    try {
      const parsed = JSON.parse(user);
      return parsed.is_admin ? "admin" : "user";
    } catch {
      return null;
    }
  },
};

export default authService;