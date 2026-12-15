import { Link, Outlet, useLocation } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Camera,
  LayoutDashboard,
  LogOut,
  MapPin,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/live", label: "Live View", icon: Activity },
  { to: "/incidents", label: "Incidents", icon: ShieldAlert },
  { to: "/cameras", label: "Cameras", icon: Camera },
  { to: "/zones", label: "Zones", icon: MapPin },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#0b0f17] text-slate-100">
      <aside className="w-full md:w-60 bg-[#111827] border-b md:border-b-0 md:border-r border-slate-800 flex flex-col">
        <div className="p-4 border-b border-slate-800 flex items-center gap-2">
          <ShieldAlert className="w-6 h-6 text-emerald-400" />
          <div>
            <div className="font-bold text-sm tracking-wide">AI SURVEILLANCE</div>
            <div className="text-xs text-slate-400">Operations Console</div>
          </div>
        </div>
        <nav className="flex-1 p-2 flex md:flex-col gap-1 overflow-x-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active = location.pathname === to;
            return (
              <Link
                key={to}
                to={to}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm whitespace-nowrap transition ${
                  active
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-300 hover:bg-slate-800/70"
                }`}
              >
                <Icon className="w-4 h-4" />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="p-3 border-t border-slate-800 flex items-center justify-between text-xs">
          <div>
            <div className="font-medium text-slate-200">{user?.username || "Operator"}</div>
            <div className="text-slate-400 uppercase">{user?.role || "viewer"}</div>
          </div>
          <button
            onClick={logout}
            className="p-2 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-rose-400"
            title="Logout"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>
      <main className="flex-1 p-4 md:p-6 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
