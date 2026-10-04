"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ApiError, login, register, safeReturnPath } from "@/lib/account";
import styles from "./account.module.css";

export function AccountForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const registering = mode === "register";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError("");
    try {
      if (registering) await register(email, password);
      else await login(email, password);
      const destination = safeReturnPath(new URLSearchParams(window.location.search).get("returnTo"));
      router.replace(destination);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "操作失败，请重试。");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className={styles.shell}>
      <Link href="/" className={styles.back}>← 返回首页</Link>
      <p className={styles.eyebrow}>聚类智学 · 个人学习空间</p>
      <h1>{registering ? "创建账号" : "欢迎回来"}</h1>
      <p className={styles.intro}>
        {registering ? "保存你的实验与学习记录，之后可在其他设备继续。" : "登录后继续上次的实验与学习。"}
      </p>
      <form onSubmit={submit} className={styles.form}>
        <label htmlFor="account-email">邮箱</label>
        <input
          id="account-email"
          type="email"
          autoComplete="email"
          required
          maxLength={320}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <label htmlFor="account-password">密码</label>
        <input
          id="account-password"
          type="password"
          autoComplete={registering ? "new-password" : "current-password"}
          required
          minLength={registering ? 12 : 1}
          maxLength={128}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        {registering && <p className={styles.hint}>至少 12 位，包含字母与数字。</p>}
        {error && <p className={styles.error} role="alert">{error}</p>}
        <button type="submit" disabled={pending} className={styles.submit}>
          {pending ? "请稍候…" : registering ? "创建账号并进入" : "登录"}
        </button>
      </form>
      <p className={styles.switch}>
        {registering ? "已有账号？" : "还没有账号？"}{" "}
        <Link href={registering ? "/login" : "/register"}>{registering ? "去登录" : "去注册"}</Link>
      </p>
    </main>
  );
}
