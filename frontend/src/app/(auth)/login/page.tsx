import { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/components/auth/LoginForm";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export const metadata: Metadata = {
  title: "Login - NetOrch",
  description: "Login to NetOrch Network Automation Platform",
};

export default function LoginPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-background to-muted p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-1 text-center">
          <CardTitle className="text-3xl font-bold">NetOrch</CardTitle>
          <CardDescription>
            Login to access the network automation platform
          </CardDescription>
        </CardHeader>
        <CardContent>
          <LoginForm />

          {/* Register Link */}
          <div className="mt-6 text-center text-sm">
            <span className="text-muted-foreground">
              Don&apos;t have an account?
            </span>{" "}
            <Link
              href="/register"
              className="text-primary font-medium hover:underline"
            >
              Register now
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
