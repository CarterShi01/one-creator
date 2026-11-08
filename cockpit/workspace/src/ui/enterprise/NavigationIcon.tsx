import {
  BarsIcon,
  BookOpenIcon,
  CogIcon,
  CommentsIcon,
  CubesIcon,
  HomeAltIcon,
  RobotIcon,
  SignOutAltIcon,
  UserCircleIcon,
  WifiIcon,
} from "@patternfly/react-icons";

export type NavigationIconName = "today" | "chat" | "agent" | "space" | "notebook" | "system" | "menu" | "account" | "logout" | "online";

const icons = {
  today: HomeAltIcon,
  chat: CommentsIcon,
  agent: RobotIcon,
  space: CubesIcon,
  notebook: BookOpenIcon,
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
