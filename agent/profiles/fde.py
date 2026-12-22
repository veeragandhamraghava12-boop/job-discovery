"""Forward deployment, solutions and implementation engineering roles."""

ALL_KEYWORDS: list[str] = [
    "Forward Deployment Engineer",
    "Solutions Engineer",
    "Implementation Engineer",
    "Technical Solutions Engineer",
    "Customer Engineer",
    "Field Engineer",
    "Deployment Engineer",
    "Integration Engineer",
    "Technical Account Engineer",
    "Solutions Architect",
    "Customer Success Engineer",
    "Professional Services Engineer",
]

TRACK_B_SIGNALS: list[str] = [
    "palantir", "scale ai", "anduril", "databricks", "snowflake",
    "llm", "generative ai", "genai", "ai platform", "data platform",
    "ml platform", "openai", "anthropic",
]

REQUIRED_TECH_SIGNALS: frozenset[str] = frozenset([
    "forward deployment",
    "solutions engineer",
    "implementation engineer",
    "technical solutions",
    "customer engineer",
    "field engineer",
    "deployment engineer",
    "integration engineer",
    "technical account",
    "solutions architect",
    "customer success engineer",
    "professional services",
    "pre-sales engineer",
    "presales engineer",
    "sales engineer",
])

TARGET_A_ROLES: list[str] = [
    "forward deployment engineer",
    "solutions engineer",
    "implementation engineer",
    "technical solutions engineer",
    "customer engineer",
    "field engineer",
    "deployment engineer",
    "integration engineer",
    "technical account engineer",
    "customer success engineer",
    "professional services engineer",
]

TARGET_B_ROLES: list[str] = [
    "solutions architect",
    "forward deployed engineer",
    "pre-sales engineer",
    "presales engineer",
    "sales engineer",
    "enterprise solutions engineer",
]

STACK_KEYWORDS: list[str] = [
    "python", "sql", "java", "javascript", "typescript",
    "aws", "azure", "gcp", "docker", "kubernetes",
    "rest api", "graphql", "ci/cd",
    "react", "node", "postgresql", "mongodb",
    "customer facing", "stakeholder", "enterprise",
    "onboarding", "implementation", "integration",
    "technical support", "proof of concept", "poc",
]

EXPANSIONS: dict[str, list[str]] = {
    "forward deployment engineer":   ["Forward Deployed Engineer", "FDE", "Field Software Engineer"],
    "solutions engineer":            ["Solutions Consultant", "Technical Solutions Consultant", "SE"],
    "implementation engineer":       ["Implementation Specialist", "Technical Implementation Engineer"],
    "technical solutions engineer":  ["Solutions Engineer", "Technical Consultant"],
    "customer engineer":             ["Customer Solutions Engineer", "Client Engineer"],
    "field engineer":                ["Field Solutions Engineer", "Field Technical Engineer"],
    "deployment engineer":           ["Deployment Specialist", "Technical Deployment Engineer"],
    "integration engineer":          ["Integration Specialist", "API Integration Engineer"],
    "technical account engineer":    ["TAM Engineer", "Technical Account Manager"],
    "solutions architect":           ["Technical Architect", "Enterprise Solutions Architect"],
    "customer success engineer":     ["CSE", "Customer Technical Engineer", "Customer Solutions Engineer"],
    "professional services engineer":["PS Engineer", "Professional Services Consultant"],
}

# Second headline keyword stored with each run
KEYWORD_B_INDEX = 1
