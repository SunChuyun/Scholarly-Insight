// Run only against the disposable local backend described in README.md.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { initializeApp, deleteApp } from "firebase/app";
import {
  getAuth,
  connectAuthEmulator,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signOut,
  deleteUser,
} from "firebase/auth";

const base = "http://127.0.0.1:8001/api";
const app = initializeApp({
  projectId: "demo-scholarly-insight",
  apiKey: "demo-key",
  authDomain: "demo-scholarly-insight.firebaseapp.com",
});
const auth = getAuth(app);
connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
const password = `Local-test-${randomUUID()}`;
const email = `frontend-${randomUUID()}@example.test`;
const created = [];
async function request(path, method = "GET", body) {
  const token = auth.currentUser ? await auth.currentUser.getIdToken() : null;
  const response = await fetch(`${base}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  assert.ok(
    response.ok,
    `${method} ${path} returned ${response.status}: ${response.ok ? "" : await response.text()}`,
  );
  return response.status === 204 ? null : response.json();
}
try {
  await request("/ready");
  const first = await createUserWithEmailAndPassword(auth, email, password);
  created.push(first.user);
  await request("/me", "PATCH", {
    display_name: "Frontend integration reader",
  });
  assert.equal(
    (await request("/me")).display_name,
    "Frontend integration reader",
  );
  const paper = await request("/papers?id=1706.03762");
  await request("/favorites", "PUT", { paper_id: paper.id });
  assert.equal(
    (
      await request(
        `/favorites/status?paper_id=${encodeURIComponent(paper.id)}`,
      )
    ).saved,
    true,
  );
  assert.equal((await request("/favorites")).items.length, 1);
  await request("/history", "POST", { paper_id: paper.id });
  await request("/history", "POST", { paper_id: paper.id });
  assert.equal((await request("/history")).items.length, 1);
  const comment = await request("/comments", "POST", {
    paper_id: paper.id,
    body: "Disposable frontend integration comment.",
  });
  const reply = await request("/comments", "POST", {
    paper_id: paper.id,
    body: "Disposable reply.",
    parent_id: comment.id,
  });
  await request(`/comments/${comment.id}`, "PATCH", {
    body: "Edited integration comment.",
  });
  assert.equal(
    (await request(`/comments?paper_id=${encodeURIComponent(paper.id)}`))
      .items[0].body,
    "Edited integration comment.",
  );
  await request(`/comments/${comment.id}`, "DELETE");
  assert.equal(
    (
      await request(
        `/comments?paper_id=${encodeURIComponent(paper.id)}&parent_id=${comment.id}`,
      )
    ).items[0].id,
    reply.id,
  );
  await request(`/comments/${reply.id}`, "DELETE");
  const subscription = await request("/subscriptions", "POST", {
    query: "frontend integration test",
    category: "cs.CL",
  });
  assert.equal(
    (
      await request(`/subscriptions/${subscription.id}`, "PATCH", {
        enabled: false,
      })
    ).enabled,
    false,
  );
  assert.equal(
    (
      await request(`/subscriptions/${subscription.id}`, "PATCH", {
        enabled: true,
      })
    ).enabled,
    true,
  );
  await request(`/subscriptions/${subscription.id}`, "DELETE");
  assert.equal((await request("/subscriptions")).items.length, 0);
  assert.equal((await request("/notifications")).unread_count, 0);
  await request("/notifications", "PATCH", { read: true });
  await signOut(auth);
  const second = await createUserWithEmailAndPassword(
    auth,
    `second-${randomUUID()}@example.test`,
    password,
  );
  created.push(second.user);
  assert.equal((await request("/favorites")).items.length, 0);
  assert.equal((await request("/history")).items.length, 0);
  await deleteUser(second.user);
  created.pop();
  await signInWithEmailAndPassword(auth, email, password);
  assert.equal((await request("/favorites")).items.length, 1);
  await request(
    `/favorites?paper_id=${encodeURIComponent(paper.id)}`,
    "DELETE",
  );
  await request("/history/all", "DELETE");
  assert.equal((await request("/history")).items.length, 0);
  assert.equal((await request("/favorites")).items.length, 0);
  console.log(
    "PASS: Firebase registration/sign-in, profile, favorites, history, comments/replies, subscriptions, notifications, and account isolation.",
  );
} finally {
  for (const user of created) await deleteUser(user).catch(() => {});
  await deleteApp(app);
}
