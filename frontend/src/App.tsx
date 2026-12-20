import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { CitizenDashboard } from "./pages/CitizenDashboard";
import { DepartmentDashboard } from "./pages/DepartmentDashboard";
import { FieldDashboard } from "./pages/FieldDashboard";
import { SuperAdminDashboard } from "./pages/SuperAdminDashboard";
import { QuantumResearchDashboard } from "./pages/QuantumResearchDashboard";

const ProtectedRoute: React.FC<{ children: React.ReactNode; allowedRoles?: string[] }> = ({ children, allowedRoles }) => {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
};

const RoleHomeRedirect: React.FC = () => {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "super_admin") return <Navigate to="/admin" replace />;
  if (user.role === "department_admin") return <Navigate to="/department" replace />;
  if (user.role === "inspection_officer" || user.role === "field_worker") return <Navigate to="/field" replace />;
  return <Navigate to="/citizen" replace />;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/" element={<RoleHomeRedirect />} />
          <Route
            path="/citizen"
            element={
              <ProtectedRoute allowedRoles={["citizen", "super_admin"]}>
                <CitizenDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/department"
            element={
              <ProtectedRoute allowedRoles={["department_admin", "super_admin"]}>
                <DepartmentDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/field"
            element={
              <ProtectedRoute allowedRoles={["inspection_officer", "field_worker", "super_admin"]}>
                <FieldDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={["super_admin"]}>
                <SuperAdminDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/quantum"
            element={
              <ProtectedRoute>
                <QuantumResearchDashboard />
              </ProtectedRoute>
            }
          />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
