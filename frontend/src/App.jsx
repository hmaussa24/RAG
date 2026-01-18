import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppProvider } from "./context/AppContext.jsx";
import Layout from "./components/Layout.jsx";
import ReposPage from "./pages/ReposPage.jsx";
import ChatPage from "./pages/ChatPage.jsx";
import IngestPage from "./pages/IngestPage.jsx";
import StatsPage from "./pages/StatsPage.jsx";
import ChunksPage from "./pages/ChunksPage.jsx";

export default function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<ReposPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/chunks" element={<ChunksPage />} />
            <Route path="/ingest" element={<IngestPage />} />
            <Route path="/stats" element={<StatsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </AppProvider>
    </BrowserRouter>
  );
}
