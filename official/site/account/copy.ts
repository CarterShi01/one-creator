import type { HomeComponentId, HomeInstanceStatus, HomePlacement, HomePlanId } from "@oc/contract/home";

/** One phrase in English and Chinese. */
export type Phrase = readonly [en: string, zh: string];

export const placementCopy: Readonly<Record<HomePlacement, Phrase>> = {
  local: ["On your computer", "装在电脑上"],
  recommended_cloud: ["On your server", "装在服务器上"],
  existing_server: ["On your server", "装在服务器上"],
};

export const statusCopy: Readonly<Record<HomeInstanceStatus, {
  readonly label: Phrase;
  readonly action: Phrase;
  /** Shown only when something needs the person's attention. */
  readonly summary: Phrase | null;
}>> = {
  ready: { label: ["Ready", "运行正常"], action: ["Open", "打开"], summary: null },
  preparing: {
    label: ["Setting up", "正在安装"],
    action: ["Continue setup", "继续安装"],
    summary: ["Installation has started. Finish it on the computer or server where you are installing OC.",
      "安装已经开始。请回到正在安装 OC 的电脑或服务器上完成它。"],
  },
  waiting_for_claim: {
    label: ["Waiting for you", "等待你确认"],
    action: ["Continue setup", "继续安装"],
    summary: ["This OC is waiting for you to confirm it is yours. Open it and follow the link it shows.",
      "这个 OC 正在等你确认它属于你。打开它，按照显示的链接操作。"],
  },
  offline: {
    label: ["Offline", "离线"],
    action: ["Try to open", "尝试打开"],
    summary: ["We have not heard from this OC lately. That is normal when its computer is off or asleep. Your work is safe on it.",
      "最近没有收到这个 OC 的消息。电脑关机或休眠时这很正常，你的工作内容仍安全地保存在上面。"],
  },
  needs_attention: {
    label: ["Needs attention", "需要处理"],
    action: ["Open and review", "打开查看"],
    summary: ["Something on this OC needs a look. Open it to see what. Your work is safe.",
      "这个 OC 有需要处理的地方。打开它查看详情，你的工作内容是安全的。"],
  },
};

export const planCopy: Readonly<Record<HomePlanId, Phrase>> = {
  free: ["Free", "免费版"],
  personal_pro: ["Personal Pro", "Personal Pro"],
  enterprise: ["Enterprise", "企业版"],
};

export const componentCopy: Readonly<Record<HomeComponentId, { readonly name: Phrase; readonly about: Phrase }>> = {
  core: {
    name: ["Basics", "基础功能"],
    about: ["Sign-in, private storage and connecting AI assistants", "登录、私有存储，以及接入 AI 助手"],
  },
  projects: {
    name: ["Projects", "项目"],
    about: ["Goals, background, decisions and materials", "目标、背景、决定和资料"],
  },
  work: {
    name: ["Tasks", "任务"],
    about: ["What to do, who does it, and the results", "要做什么、谁来做，以及结果"],
  },
  expert_teams: {
    name: ["Expert teams", "专家团队"],
    about: ["Reusable roles and skills for your AI assistants", "可复用的角色和技能，供你的 AI 助手使用"],
  },
};
