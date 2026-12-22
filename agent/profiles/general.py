"""Full stack, backend, cloud and AI engineering roles."""

ALL_KEYWORDS: list[str] = [
    # Track A
    "Full Stack Engineer",
    "Full Stack Java Developer",
    "Node.js Developer",
    "Backend Developer",
    "Java Developer",
    "AWS Engineer",
    "React Developer",
    "Angular Developer",
    "Software Engineer",
    # Track B
    "Full Stack AI Engineer",
    "GenAI Engineer",
    "LLM Engineer",
    "RAG Engineer",
    "Applied AI Engineer",
]

TRACK_B_SIGNALS: list[str] = [
    "llm", "rag", "bedrock", "genai", "generative ai", "langchain",
    "vector database", "embeddings", " mcp ", "openai", "prompt engineering",
    "huggingface", "hugging face", "fine-tuning", "finetuning",
    "anthropic", "claude", "gpt", "llama", "mistral",
]

REQUIRED_TECH_SIGNALS: frozenset[str] = frozenset([
    "software",
    "full stack", "fullstack", "full-stack",
    "frontend", "front-end", "front end",
    "backend", "back-end", "back end",
    "java",
    "javascript", "typescript",
    "python",
    "node.js", "nodejs", " node ",
    "react", "angular", "vue",
    "aws", "azure", "gcp",
    "web developer", "web engineer",
    "api developer", "api engineer",
    "cloud engineer", "cloud developer",
    "llm", " rag ", "genai", "generative ai", "langchain",
    "machine learning", "deep learning", "ml engineer",
    "ai engineer", "applied ai",
    ".net", "dotnet", "c# developer",
    "devops", " sre ",
    "data engineer", "mlops",
    "mobile developer", " ios ", "android developer",
    "platform engineer", "site reliability",
])

TARGET_A_ROLES: list[str] = [
    "full stack engineer", "full stack java developer",
    "fullstack engineer", "node.js developer", "nodejs developer",
    "backend developer", "java developer", "aws engineer",
    "react developer", "angular developer", "backend engineer",
    "software engineer", "software developer",
]

TARGET_B_ROLES: list[str] = [
    "full stack ai engineer", "genai engineer", "llm engineer",
    "rag engineer", "applied ai engineer", "ai engineer",
    "ml engineer", "machine learning engineer",
]

STACK_KEYWORDS: list[str] = [
    "typescript", "react", "node", "spring boot", "springboot",
    "aws", "kafka", "docker", "kubernetes", "k8s",
    "microservice", "graphql", "redis", "postgresql", "postgres",
    "mongodb", "terraform", "ci/cd", "rest api", "grpc",
]

EXPANSIONS: dict[str, list[str]] = {
    "full stack engineer":      ["Full Stack Developer", "Software Engineer Full Stack"],
    "full stack java developer":["Java Full Stack Engineer", "Java Full Stack Developer"],
    "node.js developer":        ["NodeJS Engineer", "Node Developer", "NodeJS Developer"],
    "backend developer":        ["Backend Engineer", "Server Side Developer"],
    "java developer":           ["Java Engineer", "Java Software Engineer", "Spring Boot Developer"],
    "aws engineer":             ["Cloud Engineer AWS", "AWS Developer", "AWS Solutions Engineer"],
    "react developer":          ["React Engineer", "React.js Developer", "Frontend React Developer"],
    "angular developer":        ["Angular Engineer", "Frontend Angular Developer"],
    "full stack ai engineer":   ["AI Software Engineer", "ML Engineer Full Stack"],
    "genai engineer":           ["Generative AI Engineer", "AI Engineer", "LLM Application Engineer"],
    "llm engineer":             ["AI Engineer", "ML Engineer", "Large Language Model Engineer"],
    "rag engineer":             ["AI Engineer", "Vector Search Engineer"],
    "applied ai engineer":      ["Machine Learning Engineer", "AI Software Engineer"],
}

# Second headline keyword stored with each run
KEYWORD_B_INDEX = 8
