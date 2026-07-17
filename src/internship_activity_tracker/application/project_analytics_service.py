from internship_activity_tracker.infrastructure.gitlab import (
    commits,
    issues,
    merge_requests,
)


async def get_project_analytics(
    client,
    users,
    gitlab_project_id: int,
    path: str,
    project_id: int,
    since=None,
    until=None,
):
    commits_count = 0
    issues_authored = 0
    issues_assigned = 0
    mrs_authored = 0
    mrs_merged = 0

    project_ids = [gitlab_project_id]

    for user in users:
        username = user.username

        # Fetch issues
        user_issues, _ = await issues.get_user_issues_graphql(
            client,
            username,
            since,
            until,
            project_ids,
        )

        for issue in user_issues:
            author = issue.get("author", {})

            if author.get("username") == username:
                issues_authored += 1

            assignees = issue.get("assignees", [])
            if any(
                assignee.get("username") == username
                for assignee in assignees
            ):
                issues_assigned += 1

        # Fetch merge requests
        user_mrs, _ = await merge_requests.get_user_mrs_graphql(
            client,
            username,
            since,
            until,
            project_ids,
        )

        for mr in user_mrs:
            author = mr.get("author", {})

            if author.get("username") == username:
                mrs_authored += 1

            if mr.get("merged_at"):
                mrs_merged += 1

        # Fetch commits
        user_commits, _ = await commits.get_user_commits_async(
            client,
            user,
            project_ids,
            since,
            until,
        )

        commits_count += len(user_commits)

    return {
        "project_id": project_id,
        "gitlab_project_id": gitlab_project_id,
        "path": path,
        "since": since,
        "until": until,
        "commits": commits_count,
        "issues_authored": issues_authored,
        "issues_assigned": issues_assigned,
        "mrs_authored": mrs_authored,
        "mrs_merged": mrs_merged,
    }