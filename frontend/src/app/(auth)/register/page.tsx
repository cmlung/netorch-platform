import { Metadata } from "next";
import Link from "next/link";
import { RegisterForm } from "@/components/auth/RegisterForm";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export const metadata: Metadata = {
  title: "Register - NetOrch",
  description: "Register for NetOrch Network Automation Platform",
};

export default function RegisterPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-background to-muted p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-1 text-center">
          <CardTitle className="text-3xl font-bold">Create Account</CardTitle>
          <CardDescription>
            Register a new account to start using NetOrch platform
          </CardDescription>
        </CardHeader>
        <CardContent>
          <RegisterForm />

          {/* Login Link */}
          <div className="mt-6 text-center text-sm">
            <span className="text-muted-foreground">
              Already have an account?
            </span>{" "}
            <Link
              href="/login"
              className="text-primary font-medium hover:underline"
            >
              Login now
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
