import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  Atom,
  Bell,
  Building2,
  Compass,
  LogOut,
  Menu,
  Moon,
  ShieldCheck,
  Sun,
  Wrench,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";
import { LanguageCode } from "../i18n/translations";

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout, language, setLanguage, darkMode, toggleDarkMode, t } = useAuth();
  const location = useLocation();
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifs, setNotifs] = useState<Array<any>>([]);
  const [mobileMenu, setMobileMenu] = useState(false);

  const loadNotifications = async () => {
    if (!user) return;
    try {
      const items = await apiRequest<any[]>("/notifications");
      setNotifs(items);
      setUnreadCount(items.filter((n) => !n.is_read).length);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadNotifications();
    const timer = setInterval(loadNotifications, 20000);
    return () => clearInterval(timer);
  }, [user]);

  const markRead = async (id: number) => {
    try {
      await apiRequest(`/notifications/${id}/read`, { method: "POST" });
      loadNotifications();
    } catch {
      // ignore
    }
  };

  const navLinks = [
    ...(user?.role === "citizen" ? [{ to: "/citizen", label: t("myComplaints"), icon: Compass }] : []),
    ...(user?.role === "department_admin" || user?.role === "super_admin"
      ? [{ to: "/department", label: t("departmentHub"), icon: Building2 }]
      : []),
    ...(user?.role === "inspection_officer" || user?.role === "field_worker" || user?.role === "super_admin"
      ? [{ to: "/field", label: t("fieldOps"), icon: Wrench }]
      : []),
    ...(user?.role === "super_admin" ? [{ to: "/admin", label: t("commandCenter"), icon: ShieldCheck }] : []),
    ...(user ? [{ to: "/quantum", label: t("quantumResearch"), icon: Atom }] : []),
  ];

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenu(!mobileMenu)}
              className="md:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Toggle Menu"
            >
              {mobileMenu ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
            <Link to="/" className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-civic-600 to-indigo-600 flex items-center justify-center text-white shadow">
                <Atom className="w-5 h-5" />
              </div>
              <div>
                <div className="font-bold text-base leading-tight">{t("appTitle")}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 hidden sm:block">{t("appSubtitle")}</div>
              </div>
            </Link>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {navLinks.map((lnk) => {
              const Icon = lnk.icon;
              const active = location.pathname.startsWith(lnk.to);
              return (
                <Link
                  key={lnk.to}
                  to={lnk.to}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? "bg-civic-50 text-civic-700 dark:bg-civic-900/40 dark:text-blue-300"
                      : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {lnk.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as LanguageCode)}
              aria-label="Select Language"
              className="text-xs px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="en">EN</option>
              <option value="te">తెలుగు</option>
              <option value="hi">हिन्दी</option>
            </select>

            <button
              type="button"
              onClick={toggleDarkMode}
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Toggle Theme"
            >
              {darkMode ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
            </button>

            {user && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen(!notifOpen)}
                  className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 relative"
                  aria-label="Notifications"
                >
                  <Bell className="w-4 h-4" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-600 text-white text-[10px] flex items-center justify-center font-bold">
                      {unreadCount}
                    </span>
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-2 w-80 max-h-96 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl p-3 space-y-2 z-50">
                    <div className="font-semibold text-xs text-slate-500 uppercase">{t("notifications")}</div>
                    {notifs.length === 0 ? (
                      <p className="text-xs text-slate-500 py-2">No notifications yet.</p>
                    ) : (
                      notifs.slice(0, 12).map((n) => (
                        <div
                          key={n.id}
                          onClick={() => markRead(n.id)}
                          className={`p-2 rounded-lg text-xs cursor-pointer border ${
                            n.is_read
                              ? "border-slate-100 dark:border-slate-800 opacity-70"
                              : "border-civic-200 bg-civic-50/50 dark:bg-civic-900/20"
                          }`}
                        >
                          <div className="font-semibold">{n.title}</div>
                          <div className="text-slate-600 dark:text-slate-400 mt-0.5">{n.message}</div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            )}

            {user && (
              <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-slate-200 dark:border-slate-700">
                <div className="text-right">
                  <div className="text-xs font-semibold">{user.full_name}</div>
                  <div className="text-[10px] text-slate-500 uppercase">{user.role.replace("_", " ")}</div>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  className="p-2 rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-900/20"
                  title={t("logout")}
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            )}
          </div>
        </div>

        {mobileMenu && user && (
          <div className="md:hidden border-t border-slate-200 dark:border-slate-800 px-4 py-3 space-y-1 bg-white dark:bg-slate-900">
            {navLinks.map((lnk) => (
              <Link
                key={lnk.to}
                to={lnk.to}
                onClick={() => setMobileMenu(false)}
                className="block px-3 py-2 rounded-lg text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                {lnk.label}
              </Link>
            ))}
            <button
              type="button"
              onClick={logout}
              className="w-full text-left px-3 py-2 rounded-lg text-sm font-medium text-red-600"
            >
              {t("logout")}
            </button>
          </div>
        )}
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6">{children}</main>
    </div>
  );
};
