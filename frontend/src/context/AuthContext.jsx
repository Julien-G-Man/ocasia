import React, { createContext, useContext, useState, useEffect } from "react";
import authService from "../services/auth";
import { sendWelcomeEmail } from "../services/emailService";

const AuthContext = createContext();

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  // Rehydrate auth state on mount
  useEffect(() => {
    const storedUser = authService.getCurrentUser();
    const token = localStorage.getItem("auth_token");

    if (storedUser && token) {
      setUser(storedUser);
      setIsAuthenticated(true);
      // The stored copy can be older than the account, e.g. without study details.
      // Drop the reply if the session or the user changed while it was on its way.
      const stored = localStorage.getItem("user");
      authService.fetchMe()
        .then((fresh) => {
          if (localStorage.getItem("auth_token") !== token || localStorage.getItem("user") !== stored) return;
          localStorage.setItem("user", JSON.stringify(fresh));
          setUser(fresh);
        })
        .catch(() => {});
    } else {
      localStorage.removeItem("auth_token");
      localStorage.removeItem("user");
    }

    setIsLoading(false);
  }, []);

  //  Auth actions 

  const login = async (identifier, password) => {
    setIsLoading(true);
    try {
      const { user } = await authService.login(identifier, password);
      setUser(user);
      setIsAuthenticated(true);
      localStorage.removeItem('lamla_guest_quiz_used');
      localStorage.removeItem('lamla_guest_tutor_messages');
      return { user };
    } catch (err) {
      setIsAuthenticated(false);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const signup = async (email, password, username) => {
    setIsLoading(true);
    try {
      const { user } = await authService.signup(email, password, username);
      setUser(user);
      setIsAuthenticated(true);
      localStorage.removeItem('lamla_guest_quiz_used');
      localStorage.removeItem('lamla_guest_tutor_messages');

      return { user };
    } catch (err) {
      setIsAuthenticated(false);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const googleAuth = async (googleToken) => {
    setIsLoading(true);
    try {
      const { user, created } = await authService.googleAuth(googleToken);
      setUser(user);
      setIsAuthenticated(true);
      localStorage.removeItem('lamla_guest_quiz_used');
      localStorage.removeItem('lamla_guest_tutor_messages');

      // Send a welcome email only on first signup — returning users don't need it
      if (created && user?.email) {
        sendWelcomeEmail({ toEmail: user.email, userName: user.username || user.email }).catch((err) =>
          console.warn("[emailService] Welcome email failed:", err)
        );
      }

      return { user };
    } catch (err) {
      setIsAuthenticated(false);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    setIsLoading(true);
    try {
      await authService.logout();
    } finally {
      setUser(null);
      setIsAuthenticated(false);
      setIsLoading(false);
    }
  };

  const markEmailVerified = (updatedUser) => {
    setUser(updatedUser);
    localStorage.setItem("user", JSON.stringify(updatedUser));
  };

  // The backend emails the verification link itself.
  const resendVerificationEmail = () => authService.resendVerificationEmail();

  // The backend emails the reset link itself; the browser never sees the token.
  const requestPasswordReset = (email) => authService.requestPasswordReset(email);

  const updateProfile = async (username) => {
    const { user } = await authService.updateProfile(username);
    setUser(user);
    return { user };
  };

  const uploadProfileImage = async (file) => {
    const { user } = await authService.uploadProfileImage(file);
    setUser(user);
    return { user };
  };

  const saveStudyProfile = async (details) => {
    setUser(await authService.saveStudyProfile(details));
  };

  const changePassword = async (old_password, new_password) => {
    return authService.changePassword(old_password, new_password);
  };

  const getUserRole = () => {
    if (!user) return null;
    return user.is_admin ? "admin" : "user";
  };

  //  Context value 
  const value = {
    user,
    isLoading,
    isAuthenticated,
    isEmailVerified: user?.is_email_verified ?? false,
    login,
    signup,
    googleAuth,
    logout,
    markEmailVerified,
    resendVerificationEmail,
    requestPasswordReset,
    updateProfile,
    saveStudyProfile,
    setAccount: setUser,
    uploadProfileImage,
    changePassword,
    getUserRole,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
