import axios from "axios";

const API_BASE_URL = "http://localhost:8000/api";

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

export const getPendingRequests = () => {
  return api.get("/requests/pending");
};

export const getRequest = (requestId) => {
  return api.get(`/requests/${requestId}`);
};

export const resolveRequest = (requestId, answer) => {
  return api.post(`/requests/${requestId}/resolve`, { answer });
};

export const getKnowledgeBase = () => {
  return api.get("/knowledge");
};

export const createKnowledgeEntry = (question, answer, context) => {
  return api.post("/knowledge", { question, answer, context });
};

export const getAppointments = (
  status = null,
  dateFrom = null,
  dateTo = null
) => {
  const params = {};
  if (status) params.status = status;
  if (dateFrom) params.date_from = dateFrom;
  if (dateTo) params.date_to = dateTo;
  return api.get("/appointments", { params });
};

export const getUpcomingAppointments = (days = 7) => {
  return api.get("/appointments/upcoming", { params: { days } });
};

export const getAppointment = (appointmentId) => {
  return api.get(`/appointments/${appointmentId}`);
};

export const createAppointment = (data) => {
  return api.post("/appointments", data);
};

export const updateAppointment = (appointmentId, data) => {
  return api.put(`/appointments/${appointmentId}`, data);
};

export const cancelAppointment = (appointmentId) => {
  return api.post(`/appointments/${appointmentId}/cancel`);
};

export const completeAppointment = (appointmentId) => {
  return api.post(`/appointments/${appointmentId}/complete`);
};

export const deleteAppointment = (appointmentId) => {
  return api.delete(`/appointments/${appointmentId}`);
};
