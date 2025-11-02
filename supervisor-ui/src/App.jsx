import React, { useState } from "react";
import "./App.css";
import Appointments from "./components/Appointments";
import Dashboard from "./components/Dashboard";
import KnowledgeBase from "./components/KnowledgeBase";
import RequestDetail from "./components/RequestDetail";

function App() {
  const [view, setView] = useState("dashboard");
  const [selectedRequestId, setSelectedRequestId] = useState(null);

  const handleRequestSelect = (requestId) => {
    setSelectedRequestId(requestId);
    setView("detail");
  };

  const handleBackToDashboard = () => {
    setSelectedRequestId(null);
    setView("dashboard");
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>AI Supervisor Dashboard</h1>
        <nav className="nav">
          <button
            className={view === "dashboard" ? "active" : ""}
            onClick={() => setView("dashboard")}
          >
            Pending Requests
          </button>
          <button
            className={view === "knowledge" ? "active" : ""}
            onClick={() => setView("knowledge")}
          >
            Knowledge Base
          </button>
          <button
            className={view === "appointments" ? "active" : ""}
            onClick={() => setView("appointments")}
          >
            Appointments
          </button>
        </nav>
      </header>

      <main className="app-main">
        {view === "dashboard" && (
          <Dashboard onRequestSelect={handleRequestSelect} />
        )}
        {view === "detail" && (
          <RequestDetail
            requestId={selectedRequestId}
            onBack={handleBackToDashboard}
          />
        )}
        {view === "knowledge" && <KnowledgeBase />}
        {view === "appointments" && <Appointments />}
      </main>
    </div>
  );
}

export default App;
