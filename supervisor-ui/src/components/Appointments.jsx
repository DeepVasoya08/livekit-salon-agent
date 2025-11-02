import React, { useEffect, useState } from "react";
import {
  cancelAppointment,
  completeAppointment,
  deleteAppointment,
  getAppointments,
  getUpcomingAppointments,
} from "../services/api";
import "./Appointments.css";

function Appointments() {
  const [appointments, setAppointments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("all");
  const [days, setDays] = useState(7);

  useEffect(() => {
    fetchAppointments();
    const interval = setInterval(fetchAppointments, 5000);
    return () => clearInterval(interval);
  }, [filter, days]);

  const fetchAppointments = async () => {
    try {
      let response;
      if (filter === "upcoming") {
        response = await getUpcomingAppointments(days);
      } else if (filter === "all") {
        response = await getAppointments();
      } else {
        response = await getAppointments(filter);
      }

      const appointmentsData = Array.isArray(response.data)
        ? response.data
        : Array.isArray(response)
        ? response
        : [];

      setAppointments(appointmentsData);
      setLoading(false);
      setError(null);
    } catch (err) {
      console.error("Error fetching appointments:", err);
      if (err.response && err.response.status === 404) {
        setError(
          "Appointments feature is not available. Please restart the API server."
        );
      } else {
        setAppointments([]);
        setError(null);
      }
      setLoading(false);
    }
  };

  const handleCancel = async (appointmentId) => {
    if (!window.confirm("Are you sure you want to cancel this appointment?")) {
      return;
    }
    try {
      await cancelAppointment(appointmentId);
      fetchAppointments();
    } catch (err) {
      console.error("Error cancelling appointment:", err);
      alert("Failed to cancel appointment");
    }
  };

  const handleComplete = async (appointmentId) => {
    if (!window.confirm("Mark this appointment as completed?")) {
      return;
    }
    try {
      await completeAppointment(appointmentId);
      fetchAppointments();
    } catch (err) {
      console.error("Error completing appointment:", err);
      alert("Failed to complete appointment");
    }
  };

  const handleDelete = async (appointmentId) => {
    if (
      !window.confirm(
        "Are you sure you want to delete this appointment? This action cannot be undone."
      )
    ) {
      return;
    }
    try {
      await deleteAppointment(appointmentId);
      fetchAppointments();
    } catch (err) {
      console.error("Error deleting appointment:", err);
      alert("Failed to delete appointment");
    }
  };

  const formatDate = (dateString) => {
    if (!dateString) return "N/A";
    const date = new Date(dateString);
    return date.toLocaleDateString("en-US", {
      weekday: "short",
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  };

  const formatDateTime = (dateString, timeString) => {
    if (!dateString || !timeString) return "N/A";
    const date = new Date(dateString);
    return `${formatDate(dateString)} at ${timeString}`;
  };

  const getStatusColor = (status) => {
    switch (status) {
      case "CONFIRMED":
        return "status-confirmed";
      case "CANCELLED":
        return "status-cancelled";
      case "COMPLETED":
        return "status-completed";
      default:
        return "";
    }
  };

  if (loading) {
    return <div className="loading">Loading appointments...</div>;
  }

  if (error) {
    return (
      <div className="error-container">
        <div className="error">Error: {error}</div>
        <p className="error-hint">
          Make sure the API server is running and has been restarted to load the
          appointments endpoints.
        </p>
      </div>
    );
  }

  return (
    <div className="appointments">
      <div className="appointments-header">
        <h2>Appointments ({appointments.length})</h2>
        <div className="filters">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="filter-select"
          >
            <option value="all">All Appointments</option>
            <option value="upcoming">Upcoming</option>
            <option value="CONFIRMED">Confirmed</option>
            <option value="CANCELLED">Cancelled</option>
            <option value="COMPLETED">Completed</option>
          </select>
          {filter === "upcoming" && (
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="days-select"
            >
              <option value={7}>Next 7 days</option>
              <option value={14}>Next 14 days</option>
              <option value={30}>Next 30 days</option>
            </select>
          )}
        </div>
      </div>

      {appointments.length === 0 ? (
        <div className="empty-state">
          <h3>No appointments found</h3>
          <p>
            {filter === "all"
              ? "There are no appointments in the system yet."
              : filter === "upcoming"
              ? `No upcoming appointments in the next ${days} days.`
              : `No ${filter.toLowerCase()} appointments found.`}
          </p>
          <p className="empty-hint">
            Appointments will appear here once customers book through the agent.
          </p>
        </div>
      ) : (
        <div className="appointments-list">
          {appointments.map((appointment) => (
            <div key={appointment.id} className="appointment-card">
              <div className="appointment-header">
                <h3>{appointment.customer_name}</h3>
                <span
                  className={`status ${getStatusColor(appointment.status)}`}
                >
                  {appointment.status}
                </span>
              </div>
              <div className="appointment-info">
                <p className="service">
                  <strong>Service:</strong> {appointment.service}
                </p>
                <p className="datetime">
                  <strong>Date & Time:</strong>{" "}
                  {formatDateTime(
                    appointment.appointment_date,
                    appointment.appointment_time
                  )}
                </p>
                <p className="duration">
                  <strong>Duration:</strong> {appointment.duration_minutes}{" "}
                  minutes
                </p>
                {appointment.customer_phone && (
                  <p className="phone">
                    <strong>Phone:</strong> {appointment.customer_phone}
                  </p>
                )}
                {appointment.notes && (
                  <div className="notes">
                    <strong>Notes:</strong>
                    <p>{appointment.notes}</p>
                  </div>
                )}
                <p className="created">
                  Created: {new Date(appointment.created_at).toLocaleString()}
                </p>
              </div>
              <div className="appointment-actions">
                {appointment.status === "CONFIRMED" && (
                  <>
                    <button
                      onClick={() => handleComplete(appointment.id)}
                      className="action-btn complete-btn"
                    >
                      ✓ Complete
                    </button>
                    <button
                      onClick={() => handleCancel(appointment.id)}
                      className="action-btn cancel-btn"
                    >
                      ✗ Cancel
                    </button>
                  </>
                )}
                <button
                  onClick={() => handleDelete(appointment.id)}
                  className="action-btn delete-btn"
                >
                  🗑 Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default Appointments;
