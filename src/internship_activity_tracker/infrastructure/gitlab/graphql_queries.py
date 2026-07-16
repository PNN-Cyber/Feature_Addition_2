# Remaining raw GraphQL query strings for operations that have no
# glabflow-native equivalent yet. See glabflow.graphql for the query
# builders/functions that replace the removed queries (user lookup,
# bulk users, merge requests, profile combined, current user).

# ── Issues ────────────────────────────────────────────────────────────────────

GQL_USER_ISSUES_AUTHORED = """
query GetAuthoredIssues($username: String!, $after: String, $first: Int) {
  issues(authorUsername: $username, first: $first, after: $after) {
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
      timelogs(first: 100) { nodes { timeSpent spentAt } }
    }
  }
}
"""

GQL_USER_ISSUES_ASSIGNED = """
query GetAssignedIssues($username: String!, $after: String, $first: Int) {
  issues(assigneeUsernames: [$username], first: $first, after: $after) {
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
      timelogs(first: 100) { nodes { timeSpent spentAt } }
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
        pathWithNamespace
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
          pathWithNamespace
          webUrl
          namespace { path }
        }
      }
    }
  }
}
"""

# ── Commits (GraphQL) ────────────────────────────────────────────────────────────
# GitLab GraphQL does NOT expose a full commit history (no equivalent of REST
# /repository/commits).  The only paginated commit source is per-MR:
# project → mergeRequest(iid) → commitsWithoutMergeCommits.

GQL_MR_COMMITS = """
query GetMRCommits($fullPath: ID!, $iid: String!, $after: String) {
  project(fullPath: $fullPath) {
    mergeRequest(iid: $iid) {
      commitsWithoutMergeCommits(after: $after, first: 50) {
        pageInfo { hasNextPage endCursor }
        nodes {
          sha
          title
          authorName
          authorEmail
          authoredDate
          webUrl
        }
      }
    }
  }
}
"""

# ── Utilities ───────────────────────────────────────────────────────────────────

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
