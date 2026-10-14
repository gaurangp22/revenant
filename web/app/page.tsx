"use client";
import Anatomy from "@/components/Anatomy";
import Bugs from "@/components/Bugs";
import FaultHunt from "@/components/FaultHunt";
import Footer from "@/components/Footer";
import Hero from "@/components/Hero";
import HowItWorks from "@/components/HowItWorks";
import LiveD1 from "@/components/LiveD1";
import LiveD3 from "@/components/LiveD3";
import Nav from "@/components/Nav";
import Results from "@/components/Results";
import Stress from "@/components/Stress";
import { DataProvider } from "@/lib/data";
import { StatusProvider } from "@/lib/status";

export default function Page() {
  return (
    <DataProvider>
      <StatusProvider>
        <Nav />
        <main>
          <Hero />
          <HowItWorks />
          <Anatomy />
          <LiveD1 />
          <LiveD3 />
          <FaultHunt />
          <Stress />
          <Results />
          <Bugs />
        </main>
        <Footer />
      </StatusProvider>
    </DataProvider>
  );
}
