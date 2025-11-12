import React, { useEffect, useState } from "react";
import { getPendingRequests } from "../services/api";
import "./Dashboard.css";

function Dashboard({ onRequestSelect }) {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchRequests();
    const interval = setInterval(fetchRequests, 2000);
    return () => clearInterval(interval);
  }, []);

  const fetchRequests = async () => {
    try {
      const response = await getPendingRequests();
      setRequests(response.data);
      setLoading(false);
      setError(null);
    } catch (err) {
      console.error("Error fetching requests:", err);
      setError("Failed to load requests");
      setLoading(false);
    }
  };

  const getTimeRemaining = (timeoutAt) => {
    if (!timeoutAt) return "N/A";
    const timeout = new Date(timeoutAt);
    const now = new Date();
    const diff = Math.max(0, Math.floor((timeout - now) / 1000));
    return `${diff}s`;
  };

  if (loading) {
    return <div className="loading">Loading pending requests...</div>;
  }

  if (error) {
    return <div className="error">Error: {error}</div>;
  }

  return (
    <div className="dashboard">
      <h2>Pending Help Requests ({requests.length})</h2>

      {requests.length === 0 ? (
        <div className="empty-state">
          <p>No pending requests. All caught up!</p>
        </div>
      ) : (
        <div className="requests-list">
          {requests.map((request) => (
            <div
              key={request.id}
              className="request-card"
              onClick={() => onRequestSelect(request.id)}
            >
              <div className="request-header">
                <h3>{request.question.substring(0, 60)}...</h3>
                <span className={`status ${request.status.toLowerCase()}`}>
                  {request.status}
                </span>
              </div>
              <div className="request-info">
                <p className="customer">
                  Customer: {request.customer_name || "Unknown"}
                  {request.customer_session_id && (
                    <span className="session-id">
                      ({request.customer_session_id.substring(0, 8)}...)
                    </span>
                  )}
                </p>
                {request.customer_session_id && (
                  <p className="live-call-indicator" style={{ color: '#4CAF50', fontWeight: 'bold' }}>
                    🟢 Active Call - Answer will be delivered in real-time
                  </p>
                )}
                <p className="time">
                  Time remaining: {getTimeRemaining(request.timeout_at)}
                </p>
                <p className="created">
                  Created: {new Date(request.created_at).toLocaleString()}
                </p>
              </div>
              {request.conversation_context && (
                <div className="context">
                  <strong>Context:</strong>
                  <pre>{request.conversation_context.substring(0, 200)}...</pre>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default Dashboard;
