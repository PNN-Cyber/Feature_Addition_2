# Remaining raw GraphQL query strings for operations that have no
# glabflow-native equivalent yet. See glabflow.graphql for the query
# builders/functions that replace the removed queries (user lookup,
# bulk users, timelogs, merge requests, profile combined, current user).

# ── Phase 2: MRs ─────────────────────────────────────────────────────────────

GQL_USER_MRS_AUTHORED = """
query GetAuthoredMRs($username: String!, $after: String) {
  user(username: $username) {
    id
    username
    name
    avatarUrl
    webUrl
    authoredMergeRequests(first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id
        iid
        title
        description
        state
        webUrl
        createdAt
        mergedAt
        closedAt
        totalTimeSpent
        upvotes
        userNotesCount
        headPipeline { status }
        timelogs(first: 100) { nodes { timeSpent spentAt } }
        commitsWithoutMergeCommits(first: 100) { nodes { sha title authorName authorEmail authoredDate webUrl } }
        project { id fullPath }
      }
    }
  }
}
"""

GQL_USER_MRS_ASSIGNED = """
query GetAssignedMRs($username: String!, $after: String) {
  user(username: $username) {
    assignedMergeRequests(first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id
        iid
        title
        description
        state
        webUrl
        createdAt
        mergedAt
        closedAt
        totalTimeSpent
        upvotes
        userNotesCount
        headPipeline { status }
        commits(first: 100) { nodes { title sha } }
        timelogs(first: 100) { nodes { timeSpent spentAt } }
        project { id fullPath }
      }
    }
  }
}
"""

# ── Phase 2: Timelogs ─────────────────────────────────────────────────────────

GQL_USER_TIMELOGS = """
query GetUserTimelogs($username: String!, $startDate: Time, $endDate: Time, $after: String) {
  timelogs(username: $username, startDate: $startDate, endDate: $endDate, first: 100, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      timeSpent
      spentAt
      summary
      issue {
        id
        iid
        title
        webUrl
        state
        projectId
      }
      mergeRequest {
        id
        iid
        title
        webUrl
        state
        project { id fullPath }
      }
      project { id fullPath }
    }
  }
}
"""

# ── Phase 3: Issues ───────────────────────────────────────────────────────────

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
      timelogs(first: 100) { nodes { timeSpent spentAt } }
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

GQL_CURRENT_USER = """
query CurrentUser {
  currentUser {
    id
    username
    name
    avatarUrl
    webUrl
    publicEmail
    createdAt
    state
  }
}
"""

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
