# Remaining raw GraphQL query strings for operations that have no
# glabflow-native equivalent yet. See glabflow.graphql for the query
# builders/functions that replace the removed queries (user lookup,
# bulk users, timelogs, merge requests, profile combined, current user).

# ── Issues ────────────────────────────────────────────────────────────────────

GQL_USER_ISSUES_AUTHORED = """
query GetAuthoredIssues($username: String!, $after: String) {
  issues(authorUsername: $username, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id
      iid
      title
      description
      state
      webUrl
      createdAt
      closedAt
      totalTimeSpent
      projectId
      labels { nodes { title } }
      milestone { title }
      assignees { nodes { username } }
    }
  }
}
"""

GQL_USER_ISSUES_ASSIGNED = """
query GetAssignedIssues($username: String!, $after: String) {
  issues(assigneeUsernames: [$username], first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id
      iid
      title
      description
      state
      webUrl
      createdAt
      closedAt
      totalTimeSpent
      projectId
      labels { nodes { title } }
      milestone { title }
    }
  }
}
"""

GQL_USER_GROUPS = """
query GetUserGroups($username: String!) {
  user(username: $username) {
    groups(first: 100) {
      nodes {
        id
        name
        fullPath
        webUrl
        visibility
        stats { members }
      }
    }
  }
}
"""

GQL_USER_PROJECTS = """
query GetUserProjects($username: String!) {
  user(username: $username) {
    contributedProjects(first: 100) {
      nodes {
        id
        name
        nameWithNamespace
        webUrl
        namespace { path }
      }
    }
    projectMemberships(first: 100) {
      nodes {
        project {
          id
          name
          nameWithNamespace
          webUrl
          namespace { path }
        }
      }
    }
  }
}
"""

# ── Utility (no glabflow-native equivalents) ──────────────────────────────────

GQL_PROJECT_FILE = """
query GetProjectFile($fullPath: ID!, $path: String!, $ref: String!) {
  project(fullPath: $fullPath) {
    repository {
      blobs(paths: [$path]) {
        nodes {
          rawBlob
        }
      }
    }
  }
}
"""

GQL_PROJECT_TREE = """
query GetProjectTree($fullPath: ID!, $ref: String!) {
  project(fullPath: $fullPath) {
    repository {
      tree(ref: $ref, recursive: true) {
        blobs {
          nodes {
            path
          }
        }
      }
    }
  }
}
"""

GQL_PROJECT_BRANCHES = """
query GetProjectBranches($fullPath: ID!) {
  project(fullPath: $fullPath) {
    repository {
      branchNames
    }
  }
}
"""
