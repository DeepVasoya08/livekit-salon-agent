import React, { useEffect, useState } from "react";
import { getKnowledgeBase } from "../services/api";
import "./KnowledgeBase.css";

function KnowledgeBase() {
  const [knowledge, setKnowledge] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchKnowledge();
    const interval = setInterval(fetchKnowledge, 5000);
    return () => clearInterval(interval);
  }, []);

  const fetchKnowledge = async () => {
    try {
      const response = await getKnowledgeBase();
      setKnowledge(response.data);
      setLoading(false);
      setError(null);
    } catch (err) {
      console.error("Error fetching knowledge:", err);
      setError("Failed to load knowledge base");
      setLoading(false);
    }
  };

  if (loading) {
    return <div className="loading">Loading knowledge base...</div>;
  }

  if (error) {
    return <div className="error">Error: {error}</div>;
  }

  return (
    <div className="knowledge-base">
      <h2>Knowledge Base ({knowledge.length} entries)</h2>
      <p className="description">
        Answers learned from previous supervisor interactions
      </p>

      {knowledge.length === 0 ? (
        <div className="empty-state">
          <p>
            No knowledge entries yet. Entries will appear here once requests are
            resolved.
          </p>
        </div>
      ) : (
        <div className="knowledge-list">
          {knowledge.map((entry) => (
            <div key={entry.id} className="knowledge-card">
              <div className="knowledge-header">
                <h3>Q: {entry.question}</h3>
                <span className="usage-count">
                  Used {entry.usage_count} times
                </span>
              </div>
              <div className="knowledge-answer">
                <strong>A:</strong> {entry.answer}
              </div>
              {entry.context && (
                <div className="knowledge-context">
                  <strong>Context:</strong> {entry.context}
                </div>
              )}
              <div className="knowledge-meta">
                <p>Added: {new Date(entry.created_at).toLocaleString()}</p>
                {entry.source_request_id && (
                  <p>
                    Source: Request {entry.source_request_id.substring(0, 8)}...
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default KnowledgeBase;
