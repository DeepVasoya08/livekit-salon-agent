import React, { useEffect, useState } from "react";
import { getRequest, resolveRequest } from "../services/api";
import "./RequestDetail.css";

function RequestDetail({ requestId, onBack }) {
  const [request, setRequest] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [answer, setAnswer] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchRequest();
    const interval = setInterval(fetchRequest, 1000);
    return () => clearInterval(interval);
  }, [requestId]);

  const fetchRequest = async () => {
    try {
      const response = await getRequest(requestId);
      setRequest(response.data);
      setLoading(false);
      setError(null);
    } catch (err) {
      console.error("Error fetching request:", err);
      setError("Failed to load request");
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!answer.trim()) {
      alert("Please provide an answer");
      return;
    }

    setSubmitting(true);
    try {
      await resolveRequest(requestId, answer);
      alert("Request resolved! Knowledge base updated.");
      onBack();
    } catch (err) {
      console.error("Error resolving request:", err);
      alert("Failed to resolve request");
    } finally {
      setSubmitting(false);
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
    return <div className="loading">Loading request details...</div>;
  }

  if (error || !request) {
    return (
      <div className="error">
        Error: {error || "Request not found"}
        <button onClick={onBack} className="back-button">
          Back to Dashboard
        </button>
      </div>
    );
  }

  return (
    <div className="request-detail">
      <button onClick={onBack} className="back-button">
        ← Back to Dashboard
      </button>

      <div className="detail-header">
        <h2>Help Request Details</h2>
        <span className={`status ${request.status.toLowerCase()}`}>
          {request.status}
        </span>
      </div>

      <div className="detail-content">
        <div className="info-section">
          <h3>Question</h3>
          <p className="question">{request.question}</p>
        </div>

        <div className="info-section">
          <h3>Customer Information</h3>
          <p>Name: {request.customer_name || "Unknown"}</p>
          <p>Session ID: {request.customer_session_id || "N/A"}</p>
          {request.customer_session_id && (
            <p style={{ color: '#4CAF50', fontWeight: 'bold' }}>
              🟢 Active Call - Your answer will be delivered to the customer in real-time during this call
            </p>
          )}
          <p>Created: {new Date(request.created_at).toLocaleString()}</p>
          {request.timeout_at && (
            <p>
              Time remaining:{" "}
              <strong>{getTimeRemaining(request.timeout_at)}</strong>
            </p>
          )}
        </div>

        {request.conversation_context && (
          <div className="info-section">
            <h3>Conversation Context</h3>
            <pre className="context">{request.conversation_context}</pre>
          </div>
        )}

        {request.status === "PENDING" && (
          <div className="resolve-section">
            <form onSubmit={handleSubmit} className="resolve-form">
              <h3>Resolve This Request</h3>
              <div className="warning-box">
                <strong>⚠️ Action Required:</strong> Please provide an answer to
                resolve this request. The answer will be sent to the customer
                and added to the knowledge base.
                {request.timeout_at &&
                  getTimeRemaining(request.timeout_at) !== "N/A" && (
                    <span className="time-warning">
                      {" "}
                      Time remaining:{" "}
                      <strong>{getTimeRemaining(request.timeout_at)}</strong>
                    </span>
                  )}
              </div>
              <div className="form-group">
                <label htmlFor="answer">Your Answer:</label>
                <textarea
                  id="answer"
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  placeholder="Enter the answer to the customer's question. This will be sent to the customer and saved to the knowledge base..."
                  rows={8}
                  required
                />
                <small>
                  This answer will be sent to the customer via SMS and added to
                  the knowledge base for future reference.
                </small>
              </div>
              <button
                type="submit"
                disabled={submitting || !answer.trim()}
                className="submit-button resolve-btn"
              >
                {submitting ? "Submitting..." : "✅ Resolve & Send Answer"}
              </button>
            </form>
          </div>
        )}

        {request.status !== "PENDING" && request.status !== "RESOLVED" && (
          <div className="info-section">
            <h3>Request Status</h3>
            <p className="status-info">
              This request is <strong>{request.status}</strong> and cannot be
              resolved.
              {request.status === "TIMEOUT" && (
                <span className="timeout-notice">
                  {" "}
                  This request timed out without a response.
                </span>
              )}
            </p>
          </div>
        )}

        {request.status !== "PENDING" && request.supervisor_response && (
          <div className="info-section">
            <h3>Supervisor Response</h3>
            <p className="response">{request.supervisor_response}</p>
            <p className="resolved-time">
              Resolved: {new Date(request.resolved_at).toLocaleString()}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

export default RequestDetail;
