// The commit this deployment was built from; open tabs compare it with their own.
export const dynamic = 'force-dynamic';

export function GET() {
 return Response.json({build: process.env.VERCEL_GIT_COMMIT_SHA || 'dev'}, {headers: {'Cache-Control': 'no-store'}});
}
