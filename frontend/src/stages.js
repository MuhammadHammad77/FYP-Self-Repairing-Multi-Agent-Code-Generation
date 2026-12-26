// Module M4 – Web interface: pipeline stages – owner: Muhammad Hammad – names from SRDS Figure 5.15

export const STAGES = {
  Submitted: { text: "The project is stored and waits to start.", tone: "blue" },
  ExtractingRequirements: { text: "The Requirements Agent reads the request and scores every requirement.", tone: "blue" },
  AwaitingEscalationAnswer: { text: "Some requirements are not clear. Please answer the questions.", tone: "amber" },
  AwaitingConfirmation: { text: "Please check the requirement list and confirm it.", tone: "amber" },
  Designing: { text: "The Architect Agent designs the database, the API and the pages.", tone: "blue" },
  GeneratingCode: { text: "The Developer Agent writes the model, the schemas and the API.", tone: "blue" },
  GeneratingTests: { text: "The QA Agent writes the tests.", tone: "blue" },
  SecurityScanning: { text: "The code is scanned for security problems.", tone: "blue" },
  Testing: { text: "The tests run in the sandbox.", tone: "blue" },
  Repairing: { text: "The Developer Agent repairs the code.", tone: "blue" },
  RepairEscalated: { text: "The code still fails after all repair cycles.", tone: "amber" },
  BundleReady: { text: "All tests pass. The application is ready.", tone: "green" },
  PartiallyCompleted: { text: "The application was accepted with open problems.", tone: "slate" },
  Aborted: { text: "The project was stopped.", tone: "slate" },
  Halted: { text: "The pipeline stopped because of a problem.", tone: "red" },
};

// The steps the pipeline goes through. After Repairing it goes back to SecurityScanning.
export const STEPS = [
  "Submitted",
  "ExtractingRequirements",
  "AwaitingEscalationAnswer",
  "AwaitingConfirmation",
  "Designing",
  "GeneratingCode",
  "GeneratingTests",
  "SecurityScanning",
  "Testing",
  "Repairing",
  "BundleReady",
];

export const FINAL_STAGES = ["BundleReady", "PartiallyCompleted", "Aborted", "Halted"];

export const stageInfo = (stage) => STAGES[stage] ?? { text: "", tone: "slate" };

// The backend sends UTC times without a zone.
export function toDate(value) {
  return new Date(/Z|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
}

export function formatDuration(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  if (h) return `${h} h ${m} min`;
  return m ? `${m} min ${seconds % 60} s` : `${seconds} s`;
}

export const percent = (value) => `${Math.round(value * 100)}%`;
