import { UserPicker } from "@/components/auth/user-picker";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

export default function LoginPage() {
  return (
    <main className="flex flex-1 items-center justify-center bg-muted/40 px-4 py-10">
      <Card className="w-full max-w-md gap-6 py-6">
        <CardHeader>
          <h1 className="text-lg font-semibold tracking-tight">Sign in</h1>
          <p className="text-sm text-muted-foreground">
            This is a demo workspace with seeded users. Pick one to continue; there are no
            passwords.
          </p>
        </CardHeader>
        <CardContent>
          <UserPicker />
        </CardContent>
      </Card>
    </main>
  );
}
