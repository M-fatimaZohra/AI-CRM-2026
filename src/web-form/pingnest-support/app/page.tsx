import SupportForm from "@/components/SupportForm";

export default function Home() {
  return (
    <main className="min-h-screen bg-gray-50 flex flex-col items-center justify-center py-12 px-4">
      <div className="w-full max-w-2xl">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900">PingNest Support</h1>
          <p className="text-gray-500 mt-2 text-sm">
            Our AI assistant is available 24/7 and typically responds within 5 minutes.
          </p>
        </div>
        <SupportForm apiBase="/api/support" />
      </div>
    </main>
  );
}
