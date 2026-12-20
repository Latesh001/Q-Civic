import React, { createContext, useContext, useEffect, useState } from "react";
import { LanguageCode, TRANSLATIONS } from "../i18n/translations";
import { apiRequest, clearAuthTokens, setAuthTokens } from "../services/api";
import { User } from "../types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  language: LanguageCode;
  darkMode: boolean;
  setLanguage: (lang: LanguageCode) => void;
  toggleDarkMode: () => void;
  t: (key: string) => string;
  login: (identifier: string, password: string) => Promise<User>;
  loginWithOtp: (identifier: string, code: string) => Promise<User>;
  demoLogin: (email: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => {
    const saved = localStorage.getItem("qcivic_user");
    return saved ? JSON.parse(saved) : null;
  });
  const [loading, setLoading] = useState(false);
  const [language, setLanguageState] = useState<LanguageCode>(() => {
    return (localStorage.getItem("qcivic_lang") as LanguageCode) || "en";
  });
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    return localStorage.getItem("qcivic_theme") === "dark";
  });

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem("qcivic_theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  const setLanguage = (lang: LanguageCode) => {
    setLanguageState(lang);
    localStorage.setItem("qcivic_lang", lang);
  };

  const toggleDarkMode = () => setDarkMode((prev) => !prev);

  const t = (key: string) => TRANSLATIONS[language][key] || TRANSLATIONS.en[key] || key;

  const login = async (identifier: string, password: string): Promise<User> => {
    setLoading(true);
    try {
      const data = await apiRequest<{ access_token: string; refresh_token: string; user: User }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      setAuthTokens(data.access_token, data.refresh_token);
      localStorage.setItem("qcivic_user", JSON.stringify(data.user));
      setUser(data.user);
      if (data.user.preferred_language) {
        setLanguage(data.user.preferred_language);
      }
      return data.user;
    } finally {
      setLoading(false);
    }
  };

  const loginWithOtp = async (identifier: string, code: string): Promise<User> => {
    setLoading(true);
    try {
      const data = await apiRequest<{ access_token: string; refresh_token: string; user: User }>("/auth/login-otp/verify", {
        method: "POST",
        body: JSON.stringify({ target: identifier, code }),
      });
      setAuthTokens(data.access_token, data.refresh_token);
      localStorage.setItem("qcivic_user", JSON.stringify(data.user));
      setUser(data.user);
      if (data.user.preferred_language) {
        setLanguage(data.user.preferred_language);
      }
      return data.user;
    } finally {
      setLoading(false);
    }
  };

  const demoLogin = async (email: string): Promise<User> => {
    setLoading(true);
    try {
      const data = await apiRequest<{ access_token: string; refresh_token: string; user: User }>("/auth/demo-login", {
        method: "POST",
        body: JSON.stringify({ target: email }),
      });
      setAuthTokens(data.access_token, data.refresh_token);
      localStorage.setItem("qcivic_user", JSON.stringify(data.user));
      setUser(data.user);
      if (data.user.preferred_language) {
        setLanguage(data.user.preferred_language);
      }
      return data.user;
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {
    const refresh = localStorage.getItem("qcivic_refresh_token");
    try {
      if (refresh) {
        await apiRequest("/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: refresh }),
        });
      }
    } catch {
      // ignore
    }
    clearAuthTokens();
    setUser(null);
  };

  const refreshUser = async () => {
    try {
      const me = await apiRequest<User>("/auth/me");
      localStorage.setItem("qcivic_user", JSON.stringify(me));
      setUser(me);
    } catch {
      // ignore
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        language,
        darkMode,
        setLanguage,
        toggleDarkMode,
        t,
        login,
        loginWithOtp,
        demoLogin,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
