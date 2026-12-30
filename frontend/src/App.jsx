import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { TopNavigation } from './components/layout/TopNavigation'
import { useBackendHealth } from './hooks/useBackendHealth'
import { MapWorkspace } from './pages/MapWorkspace'

export default function App() {
  const health = useBackendHealth()

  return (
    <BrowserRouter>
      <div className="flex h-screen w-screen flex-col overflow-hidden bg-ops-bg text-slate-100">
        <TopNavigation health={health} />
        <Routes>
          <Route path="/" element={<MapWorkspace health={health} />} />
          <Route
            path="/fleet"
            element={<MapWorkspace health={health} initialOpenPanel="fleet" />}
          />
          <Route
            path="/operations"
            element={
              <MapWorkspace health={health} initialOpenPanel="operations" />
            }
          />
          <Route
            path="/weather"
            element={<MapWorkspace health={health} initialOpenPanel="weather" />}
          />
          <Route
            path="/reports"
            element={<MapWorkspace health={health} initialOpenPanel="history" />}
          />
          <Route
            path="/settings"
            element={
              <MapWorkspace health={health} initialOpenPanel="settings" />
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </BrowserRouter>
  )
}
