// Module M4 – Web interface: routes – owner: Muhammad Hammad – implements FR-UI-01..04
import { Link, Route, Routes } from "react-router-dom";
import { AuthProvider, OnlyLoggedOut, RequireLogin } from "./auth.jsx";
import Layout from "./components/Layout.jsx";
import { Card, ErrorBoundary } from "./components/ui.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Interpretations from "./pages/Interpretations.jsx";
import Login from "./pages/Login.jsx";
import NewProject from "./pages/NewProject.jsx";
import Progress from "./pages/Progress.jsx";
import Project from "./pages/Project.jsx";
import Questions from "./pages/Questions.jsx";
import Register from "./pages/Register.jsx";
import Requirements from "./pages/Requirements.jsx";
import Results from "./pages/Results.jsx";

function NotFound() {
  return (
    <Card title="Page not found">
      <Link to="/" className="text-sm font-medium text-indigo-700 underline">Go to my projects</Link>
    </Card>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route element={<OnlyLoggedOut />}>
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
            </Route>
            <Route element={<RequireLogin />}>
              <Route index element={<Dashboard />} />
              <Route path="/projects/new" element={<NewProject />} />
              <Route path="/projects/:projectId" element={<Project />}>
                <Route index element={<Progress />} />
                <Route path="questions" element={<Questions />} />
                <Route path="requirements" element={<Requirements />} />
                <Route path="interpretations" element={<Interpretations />} />
                <Route path="results" element={<Results />} />
              </Route>
            </Route>
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </ErrorBoundary>
  );
}
