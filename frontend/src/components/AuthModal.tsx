import React, { useEffect, useRef, useState } from 'react';
import { KeyRound, Lock, LogOut, ShieldCheck, UserPlus, X } from 'lucide-react';
import { useGsapModalPop } from '../hooks/useGsapAnimations';
import { changePassword, logoutSession } from '../services/api';
import { useAppStore } from '../stores/useAppStore';
import { RegisterForm, SignInForm } from './AuthForms';

export const AuthModal: React.FC = () => {
  const { user, expiresAt, authConfig, authModalOpen, setAuthModalOpen } = useAppStore();

  const [tab, setTab] = useState<'login' | 'register' | 'security'>(user ? 'security' : 'login');
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const backdropRef = useRef<HTMLDivElement>(null);
  const modalCardRef = useRef<HTMLDivElement>(null);
  useGsapModalPop(authModalOpen, backdropRef, modalCardRef);

  useEffect(() => {
    if (authModalOpen) {
      setErr(null);
      setInfo(null);
      setTab(user ? 'security' : 'login');
    }
  }, [authModalOpen, user]);

  if (!authModalOpen) return null;

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setErr(null);
    setInfo(null);
    try {
      await changePassword(curPw, newPw);
      setCurPw('');
      setNewPw('');
      setInfo('Password updated.');
    } catch (e: any) {
      setErr(e.message || 'Password update failed');
    } finally {
      setLoading(false);
    }
  }

  async function handleLogout() {
    setLoading(true);
    await logoutSession();
    setLoading(false);
    setAuthModalOpen(false);
  }

  const minsLeft = expiresAt ? Math.max(0, Math.round((expiresAt - Date.now()) / 60000)) : null;

  return (
    <div
      ref={backdropRef}
      className="fixed inset-0 z-50 bg-slate-950/55 backdrop-blur-[2px] flex items-center justify-center p-4"
    >
      <div
        ref={modalCardRef}
        className="bg-[#0F172A]/95 backdrop-blur-xl border border-white/15 rounded-2xl w-full max-w-md shadow-[0_24px_60px_-15px_rgba(0,0,0,0.65)] overflow-hidden text-[#E2E8F0]"
      >
        <div className="px-6 py-4 bg-[#1E293B]/80 border-b border-white/10 text-[#F8FAFC] flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold text-sm">
            <ShieldCheck className="h-4 w-4 text-[#38BDF8]" />
            Account &amp; Security
          </div>
          <button onClick={() => setAuthModalOpen(false)} className="text-[#94A3B8] hover:text-[#F8FAFC]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex border-b border-white/10 bg-[#0F172A]/60 text-xs font-medium">
          {!user && (
            <>
              <button
                onClick={() => {
                  setTab('login');
                  setErr(null);
                }}
                className={`flex-1 py-2.5 flex items-center justify-center gap-1.5 ${
                  tab === 'login' ? 'bg-[#1E293B]/70 text-[#38BDF8] border-b-2 border-[#38BDF8] font-semibold' : 'text-[#94A3B8]'
                }`}
              >
                <Lock className="h-3.5 w-3.5" /> Sign In
              </button>
              {authConfig?.self_registration_enabled !== false && (
                <button
                  onClick={() => {
                    setTab('register');
                    setErr(null);
                  }}
                  className={`flex-1 py-2.5 flex items-center justify-center gap-1.5 ${
                    tab === 'register' ? 'bg-[#1E293B]/70 text-[#38BDF8] border-b-2 border-[#38BDF8] font-semibold' : 'text-[#94A3B8]'
                  }`}
                >
                  <UserPlus className="h-3.5 w-3.5" /> Register
                </button>
              )}
            </>
          )}
          {user && (
            <button
              onClick={() => setTab('security')}
              className="flex-1 py-2.5 flex items-center justify-center gap-1.5 bg-[#1E293B]/70 text-[#38BDF8] border-b-2 border-[#38BDF8] font-semibold"
            >
              <KeyRound className="h-3.5 w-3.5" /> Active Session
            </button>
          )}
        </div>

        <div className="p-6 space-y-4">
          {err && <div className="p-2.5 rounded bg-red-50 border border-red-200 text-xs text-red-700">{err}</div>}
          {info && <div className="p-2.5 rounded bg-teal-50 border border-teal-200 text-xs text-teal-900">{info}</div>}

          {!user && tab === 'login' && <SignInForm onSuccess={() => setAuthModalOpen(false)} />}
          {!user && tab === 'register' && <RegisterForm onSuccess={() => setAuthModalOpen(false)} />}

          {user && tab === 'security' && (
            <div className="space-y-4 text-xs">
              <div className="p-3 bg-[#1E293B]/70 border border-white/10 rounded-lg space-y-1">
                <div className="font-semibold text-[#F8FAFC]">{user.full_name}</div>
                <div className="text-[#94A3B8]">
                  @{user.username} · {user.email} · <strong className="uppercase text-[#34D399]">{user.role.replace('_', ' ')}</strong>
                </div>
                {minsLeft !== null && (
                  <div className="text-[11px] text-[#94A3B8]">Session valid (~{minsLeft}m remaining)</div>
                )}
              </div>

              <form onSubmit={handleChangePassword} className="space-y-2.5 pt-2 border-t border-white/10">
                <div className="font-semibold text-[#F8FAFC]">Change Password</div>
                <input
                  required
                  type="password"
                  value={curPw}
                  onChange={(e) => setCurPw(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-white/15 rounded-lg"
                  placeholder="Current password"
                />
                <input
                  required
                  type="password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-white/15 rounded-lg"
                  placeholder="New password (8+ chars, Aa-Zz, 0-9)"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-2 rounded-lg bg-gradient-to-r from-[#38BDF8] to-[#818CF8] text-[#0F172A] font-bold hover:opacity-95 transition-opacity"
                >
                  Update Password
                </button>
              </form>

              <button
                onClick={handleLogout}
                disabled={loading}
                className="w-full py-2 rounded-lg border border-red-300 text-red-700 hover:bg-red-50 font-medium inline-flex items-center justify-center gap-1.5"
              >
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
