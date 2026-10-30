import {
  HOME_CATALOG_SCHEMA,
  type HomeCatalogView,
  type HomeComponentId,
  type HomePlanId,
} from "../../../contract/home.js";

export const CATALOG_VERSION = 1;

const plans: HomeCatalogView["plans"] = [
  {
    id: "free",
    name: "Free",
    audience: "One person building a private work system",
    capabilities: [
      "projects.core",
      "work.manual",
      "expert_teams.core",
      "agent.single",
      "lifecycle.full",
    ],
    self_serve: true,
    billing: null,
  },
  {
    id: "personal_pro",
    name: "Personal Pro",
    audience: "One power user who needs deeper automation and more resources",
    capabilities: [
      "projects.core",
      "projects.advanced_history",
      "work.manual",
      "work.automation",
      "work.scheduling",
      "work.evaluation",
      "expert_teams.core",
      "expert_teams.automated_generation",
      "expert_teams.evaluation",
      "instances.multiple_personal",
      "agents.multiple_personal",
      "lifecycle.full",
    ],
    self_serve: true,
    billing: { currency: "usd", amount_minor: 1900, interval: "month" },
  },
  {
    id: "enterprise",
    name: "Enterprise",
    audience: "Organizations coordinating people, agents, machines, and policy",
    capabilities: [
      "projects.core",
      "projects.organization_policy",
      "work.manual",
      "work.automation",
      "work.approvals",
      "work.audit",
      "expert_teams.core",
      "expert_teams.shared_catalog",
      "expert_teams.governance",
      "identity.organization",
      "identity.sso_scim",
      "instances.fleet",
      "operations.ha",
      "operations.support_sla",
      "lifecycle.full",
    ],
    self_serve: false,
    billing: null,
  },
];

const components: HomeCatalogView["components"] = [
  {
    id: "core",
    name: "Core",
    promise: "Identity, private storage, Agent connection, lifecycle, and product shell",
    required: true,
    default_enabled: true,
  },
  {
    id: "projects",
    name: "Projects",
    promise: "Durable intent, context, decisions, and resources",
    required: false,
    default_enabled: true,
  },
  {
    id: "work",
    name: "Work",
    promise: "Action, execution, review, and delivery",
    required: false,
    default_enabled: true,
  },
  {
    id: "expert_teams",
    name: "Expert Teams",
    promise: "Reusable roles and skills grounded in evidence and experience",
    required: false,
    default_enabled: true,
  },
];

export const PLAN_IDS = new Set<HomePlanId>(plans.map((plan) => plan.id));
export const COMPONENT_IDS = new Set<HomeComponentId>(components.map((component) => component.id));
export const DEFAULT_COMPONENTS = components
  .filter((component) => component.default_enabled)
  .map((component) => component.id);

export function homeCatalog(): HomeCatalogView {
  return {
    schema: HOME_CATALOG_SCHEMA,
    version: CATALOG_VERSION,
    plans,
    components,
  };
}

export function capabilitiesFor(planId: HomePlanId): readonly string[] {
  return plans.find((plan) => plan.id === planId)?.capabilities ?? [];
}

