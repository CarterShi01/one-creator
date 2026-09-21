import {
  AutomationIcon,
  BarsIcon,
  BookOpenIcon,
  CogIcon,
  CommentsIcon,
  CubesIcon,
  HomeAltIcon,
  SignOutAltIcon,
  TasksIcon,
  UserCircleIcon,
  WifiIcon,
} from "@patternfly/react-icons";

export type NavigationIconName = "today" | "chat" | "automation" | "workbench" | "space" | "knowledge" | "system" | "menu" | "account" | "logout" | "online";

const icons = {
  today: HomeAltIcon,
  chat: CommentsIcon,
  automation: AutomationIcon,
  workbench: TasksIcon,
  space: CubesIcon,
  knowledge: BookOpenIcon,
  system: CogIcon,
  menu: BarsIcon,
  account: UserCircleIcon,
  logout: SignOutAltIcon,
  online: WifiIcon,
} as const;

export function NavigationIcon({ name }: { readonly name: NavigationIconName }) {
  const Icon = icons[name];
  return <Icon aria-hidden />;
}
