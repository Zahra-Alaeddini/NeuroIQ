import './globals.css';
import type { Metadata } from 'next';
export const metadata: Metadata = { title: 'NeuroIQ | qEEG Intelligence', description: 'Local-first qEEG image review workspace' };
export default function RootLayout({ children }: { children: React.ReactNode }) { return <html lang="en"><body>{children}</body></html>; }
