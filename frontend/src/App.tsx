import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ThemeProvider } from "./hooks/useTheme";
import { AuditPage } from "./pages/AuditPage";
import { BankConsolePage } from "./pages/BankConsolePage";
import { BenchmarkPage } from "./pages/BenchmarkPage";
import { DataPage } from "./pages/DataPage";
import { DesignSystemPage } from "./pages/DesignSystemPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { RadarPage } from "./pages/RadarPage";
import { RingCasePage } from "./pages/RingCasePage";
import { SettingsPage } from "./pages/SettingsPage";
import { TrainingPage } from "./pages/TrainingPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 3000,
    },
  },
});

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<OverviewPage />} />
              <Route path="/data" element={<DataPage />} />
              <Route path="/training" element={<TrainingPage />} />
              <Route path="/radar" element={<RadarPage />} />
              <Route path="/rings/:id" element={<RingCasePage />} />
              <Route path="/banks/:id" element={<BankConsolePage />} />
              <Route path="/benchmark" element={<BenchmarkPage />} />
              <Route path="/privacy" element={<PrivacyPage />} />
              <Route path="/audit" element={<AuditPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/design" element={<DesignSystemPage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

export default App;
