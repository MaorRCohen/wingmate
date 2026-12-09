import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import { FormProvider } from "@/i18n/FormProvider";
import { HomeRedirect, RequireAccount } from "@/routing/guards";
import { SessionProvider } from "@/session/SessionProvider";
import { useSession } from "@/session/context";
import { AppShell } from "@/pages/app/AppShell";
import { JourneyPage } from "@/pages/app/JourneyPage";
import { JourneyWeekPage } from "@/pages/app/JourneyWeekPage";
import { MePage } from "@/pages/app/MePage";
import { SettingsPage } from "@/pages/app/SettingsPage";
import { TalkPage } from "@/pages/app/TalkPage";
import { TermsPage } from "@/pages/app/TermsPage";
import { LoginPage } from "@/pages/LoginPage";
import { SignupPage } from "@/pages/SignupPage";
import { WelcomePage } from "@/pages/welcome/WelcomePage";

/** The session, and the address form the whole app writes in: the account's own, plural before login. */
export function AppProviders({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <SessionProvider>
      <AccountForm>{children}</AccountForm>
    </SessionProvider>
  );
}

function AccountForm({ children }: Readonly<{ children: ReactNode }>) {
  const { me } = useSession();
  return <FormProvider form={me?.address_form ?? "p"}>{children}</FormProvider>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/signup" element={<SignupPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/welcome"
        element={
          <RequireAccount tutorial>
            <WelcomePage />
          </RequireAccount>
        }
      />
      <Route
        path="/app"
        element={
          <RequireAccount>
            <AppShell />
          </RequireAccount>
        }
      >
        <Route index element={<Navigate to="talk" replace />} />
        <Route path="talk" element={<TalkPage />} />
        <Route path="me" element={<MePage />} />
        <Route path="journey" element={<JourneyPage />} />
        <Route path="journey/weeks/:weekId" element={<JourneyWeekPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="terms" element={<TermsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppProviders>
        <AppRoutes />
      </AppProviders>
    </BrowserRouter>
  );
}
