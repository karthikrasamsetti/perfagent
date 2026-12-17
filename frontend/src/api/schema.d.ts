export interface paths {
    "/api/timings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Request times per route
         * @description For each API route since this server started: requests, average and slowest time, and average and most database queries per request. Paths are route templates; no IDs are kept. Every API response also carries a `Server-Timing` header. Admins only.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["api_timings_api_timings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List notifications
         * @description Read recent run and Git updates in readable projects.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["notifications_api_notifications_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/notifications/seen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Mark notifications read
         * @description Advance your read time in the active organization.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["mark_seen_api_notifications_seen_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/export/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Git export options
         * @description The Git hosts users may push to (if restricted) and the CI systems a pipeline file can be generated for.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["export_settings_api_export_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/export/git": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Save a test to Git
         * @description Builds a ready-to-run performance framework around the approved k6 test (test, config, CI pipeline file, README) and commits and pushes it to the repository and branch given. A one-time `git_token` is used for this call only and never stored; without one, https pushes use the project's saved push access for its own repository. `commit_message` (optional, up to 2000 characters) replaces the default message.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["export_git_api_scripts__script_id__export_git_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/export/zip": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Download a test as a framework zip
         * @description The same framework as 'Save a test to Git', as a .zip download instead of a push.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["export_zip_api_scripts__script_id__export_zip_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/git/scan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Browse a repository for tests
         * @description Lists the PerfAgent tests and other load scripts found in a repository branch. Read-only; the token is used for this call only.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["git_scan_api_git_scan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/git/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import a test from Git
         * @description Loads one PerfAgent test from a repository back as an editable plan (and its data file, if it was committed).
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["git_import_api_git_import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/git/script": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * View another script from Git
         * @description Returns the text of a script in the repository that was not made by PerfAgent, for reference or to run as your own script.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["git_script_api_git_script_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jenkins/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Jenkins options
         * @description The Jenkins hosts users may call, if restricted.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["jenkins_settings_api_jenkins_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jenkins/trigger": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start a Jenkins build
         * @description Starts the Jenkins job for a saved test with the test name and environment as parameters. This causes Jenkins to run the load test.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["jenkins_trigger_api_jenkins_trigger_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jenkins/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Follow a Jenkins build
         * @description Whether the build is queued, running or finished, the next part of its console output, and the k6 results once it is done.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["jenkins_status_api_jenkins_status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jenkins/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Stop a Jenkins build
         * @description Aborts a running build.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["jenkins_stop_api_jenkins_stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/jenkins/setup-job": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create or update the Jenkins job
         * @description Creates the Pipeline job for a framework in Jenkins, or updates it, so the saved tests can be run there.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["jenkins_setup_job_api_jenkins_setup_job_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/integrations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Saved Git and Jenkins details
         * @description The non-secret details remembered for a plan (repository, branch, job) and the last-used defaults, so forms can be pre-filled. Tokens are never stored, so they are never returned.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_integrations_api_integrations_get"];
        put?: never;
        post?: never;
        /**
         * Forget saved details
         * @description Forgets the saved Git details, Jenkins details, or both, for a plan.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["forget_integrations_api_integrations_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chat/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Is conversation mode on, and its limits
         * @description Tells the UI whether the Conversation tab should be shown, and the limits in force (messages per conversation, message size).
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["chat_config_api_chat_config_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chat/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List recent conversations
         * @description The most recent planning conversations, newest first, for the 'Recent conversations' menu.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_sessions_api_chat_sessions_get"];
        put?: never;
        /**
         * Start a conversation
         * @description Opens a new planning conversation with the user's first message (and, optionally, a pasted Postman / OpenAPI / HAR collection) and runs the first turn. Secrets in the message are masked before it is stored or sent to the AI.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["start_session_api_chat_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chat/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Open one conversation
         * @description Returns a conversation as the UI shows it. Used to resume after a page refresh or an app restart.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_session_view_api_chat_sessions__session_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete a conversation
         * @description Forgets a conversation and its saved state. Plans already built from it are kept.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["delete_session_api_chat_sessions__session_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chat/sessions/{session_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send the next message
         * @description Adds a user message to a conversation and runs the turn: the AI updates the draft and replies. If the draft is complete and the message asks to go ahead, the plan is built in the same call.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["send_message_api_chat_sessions__session_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/chat/sessions/{session_id}/build": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Build the plan from the draft
         * @description Hands the conversation's draft to the planner and saves the plan for review. Refused with 409 while the target or the endpoints are still missing. Nothing is generated or run.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["build_plan_api_chat_sessions__session_id__build_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/reporting/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Run history for a stakeholder role
         * @description Past runs, newest first, with each run's fields limited to what the given role may see (executive, qa_lead, engineer, viewer). Optionally filtered by target or verdict. The optional overview aggregates all matching runs independently of pagination and includes up to 120 recent trend points. Reads stored data only.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["reporting_runs_api_reporting_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/reporting/trend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * A metric's trend across runs
         * @description The chosen metric (p95, p99, error rate, avg or RPS) across recent runs, oldest to newest, as points for a trend chart. Optionally filtered by target or plan. Reads stored data only; no AI.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["reporting_trend_api_reporting_trend_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/release-policy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Approve a release baseline
         * @description Set the reference run and release budgets for its test environment.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["approve_release_policy_api_runs__run_id__release_policy_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/release-policies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List release baselines for a test
         * @description Show the approved baseline run and release budgets for each environment of one test.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_release_policies_api_plans__plan_id__release_policies_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/drafts/{stage}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read workspace draft
         * @description Restore a saved Describe, Review or Quick start draft without changing its approved plan.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_workspace_draft_api_projects__project_id__drafts__stage__get"];
        /**
         * Save workspace draft
         * @description Save local editor inputs without generating a script or starting a run.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["save_workspace_draft_api_projects__project_id__drafts__stage__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/ci-results": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import a k6 CI summary
         * @description Attach aggregate k6 measurements and threshold results to a local project test.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["import_ci_result_api_projects__project_id__ci_results_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/imported-results": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import a k6 result without a test
         * @description Create a report-only test from a k6 JSON summary alone. No plan is reconstructed, no load is sent, and no planned targets or approved requirements are claimed. The same result imports once.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["import_k6_result_artifact_api_projects__project_id__imported_results_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/ci-analysis": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Explain an imported CI run
         * @description Generate and save an explanation from the run’s recorded aggregate k6 measurements.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["analyze_ci_report_api_runs__run_id__ci_analysis_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/ci-publishers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List result publishers
         * @description List project result publishers and last imported results.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_ci_publishers_api_projects__project_id__ci_publishers_get"];
        put?: never;
        /**
         * Create result publisher
         * @description Issue a write-only credential for a mapped test and environment.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["create_ci_publisher_api_projects__project_id__ci_publishers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/ci-publishers/{publisher_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Revoke result publisher
         * @description Revoke the publisher credential and preserve its imported reports.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["revoke_ci_publisher_api_projects__project_id__ci_publishers__publisher_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ci-publishers/{publisher_id}/results": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Publish external CI result
         * @description Receive a k6 summary using the scoped publisher credential.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["publish_ci_result_api_ci_publishers__publisher_id__results_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ci-publishers/{publisher_id}/telemetry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Publish live CI measurements
         * @description Updates the tracked GitHub run with one bounded k6 sample using its scoped publisher credential.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["publish_telemetry_api_ci_publishers__publisher_id__telemetry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/release-timeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Release timeline
         * @description One entry per release label and environment, newest first: the release decision (ready, blocked or needs evidence) of the latest full run of each test for that release, its p95, error rate and throughput, and the change in p95 from the previous release of the same test.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["release_timeline_api_projects__project_id__release_timeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List performance projects
         * @description List project names, non-secret repository settings and test counts.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_projects_api_projects_get"];
        put?: never;
        /**
         * Create a performance project
         * @description Create a named project with target, environment and optional Git framework settings.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["create_project_api_projects_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Update project settings
         * @description Update project identity, default target and non-secret Git configuration.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["update_project_api_projects__project_id__put"];
        post?: never;
        /**
         * Delete a project
         * @description Delete a project with its tests, scripts, runs and reports. Refused while one of its runs is in progress. The activity log keeps a record of the deletion.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["delete_project_api_projects__project_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/dashboard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Project dashboard summary
         * @description Aggregate test counts, runs, requests and pass rate within one project.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["project_dashboard_api_projects__project_id__dashboard_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/admin/dashboard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Administrator overview of all projects
         * @description Cross-project summaries. Requires X-Perfagent-Admin matching ADMIN_API_TOKEN on the server.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["admin_dashboard_api_admin_dashboard_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/project": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Assign a test to a project
         * @description Attach an existing plan and its execution history to the selected project.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["attach_test_api_plans__plan_id__project_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/workloads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List saved workload profiles
         * @description List named load shapes and threshold sets saved for this reusable test.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_workloads_api_plans__plan_id__workloads_get"];
        put?: never;
        /**
         * Save a named workload profile
         * @description Save or update a named load shape and threshold set without changing completed runs.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["save_workload_api_plans__plan_id__workloads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/github-workflows/{plan_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Save GitHub execution mapping
         * @description Verify workflow access and save a mapping to a project test.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["save_github_workflow_api_projects__project_id__github_workflows__plan_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/github-actions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read GitHub execution option
         * @description Show the approved GitHub repository, workflow and execution inputs for this test.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["github_execution_option_api_plans__plan_id__github_actions_get"];
        put?: never;
        /**
         * Dispatch GitHub workflow
         * @description Explicitly start the configured workflow without running local k6.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["dispatch_github_run_api_plans__plan_id__github_actions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/github-actions/prelaunch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check committed workload
         * @description Resolve the Git ref and check committed workflow, script, environment and saved script identity. `pins_commit` reports whether the workflow accepts a `commit` input, so dispatch can pin the reviewed commit.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["github_prelaunch_api_plans__plan_id__github_actions_prelaunch_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/github-actions/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read GitHub run status
         * @description Read the status of a dispatched workflow.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["github_run_status_api_plans__plan_id__github_actions__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/github-actions/{run_id}/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import dispatched GitHub result
         * @description Download the linked run's k6 artifact and save its report.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["import_github_run_api_plans__plan_id__github_actions__run_id__import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/external-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List tracked pipeline runs
         * @description List recent durable external job records in the local workspace. Pass `project_id` to keep one project's runs.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["recent_external_runs_api_external_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/external-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List a project's pipeline runs
         * @description List the project's tracked external jobs, newest first, with a provider-neutral `stage`.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["project_external_runs_api_projects__project_id__external_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/external-runs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Inspect a tracked pipeline run
         * @description Read the saved runner state, release, result import and source pipeline.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["external_run_api_projects__project_id__external_runs__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/external-runs/{job_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Retry pipeline reconciliation
         * @description Retry tracking or result import for the existing job without starting new load.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["retry_external_run_api_projects__project_id__external_runs__job_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Who am I
         * @description The signed-in person, the organization this request acts in with their role, and every organization they belong to. Local mode reports the built-in local organization.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["me_api_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organizations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create an organization
         * @description Create an organization with a unique address name; the creator becomes its owner. Hosted workspaces only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["create_organization_api_organizations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List members
         * @description Members of the current organization with their roles. Admins and owners also see open invitations.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_members_api_organization_members_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/invitations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Invite someone
         * @description Invite an email address with a role. Returns a one-time token once; only its hash is stored. Admins and owners only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["invite_api_organization_invitations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/invitations/{invitation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Revoke an invitation
         * @description Revoke an open invitation in the current organization. Admins and owners only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["revoke_invitation_api_organization_invitations__invitation_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/invitations/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept an invitation
         * @description Join the organization an invitation is for. Each token works once and expires after seven days.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["accept_invitation_api_invitations_accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/members/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove a member
         * @description Remove someone from the current organization. The last owner cannot be removed.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["remove_member_api_organization_members__user_id__delete"];
        options?: never;
        head?: never;
        /**
         * Change a member's role
         * @description Change a member's role. Only owners grant or remove the owner role, and one owner always remains.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        patch: operations["change_role_api_organization_members__user_id__patch"];
        trace?: never;
    };
    "/api/organization/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Export organization data
         * @description Download every record the current organization owns as JSON, with members. Tokens, secrets, passwords and credentials are removed. Owners only.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["export_organization_api_organization_export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Usage and limits
         * @description This month's runs, requests, AI tokens and cost, plus projects, tests, members, the organization's limits and any scheduled deletion.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["usage_api_organization_usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/limits": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set organization limits
         * @description Set or clear caps on runs per month, virtual users, requests per second, run length and AI spend per month (whole US dollars). Runs that would exceed a limit are refused before they start, and AI requests are refused once the month's AI spend reaches its cap. Owners only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["set_limits_api_organization_limits_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Schedule the organization for deletion
         * @description Schedule the current organization and all of its projects, tests, runs, reports and settings for permanent deletion after a seven-day waiting period. Owners only; confirm by typing the address name. The local organization cannot be deleted.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["schedule_deletion_api_organization_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/deletion/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel a scheduled deletion
         * @description Cancel the scheduled deletion of the current organization before its date. Owners only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["cancel_deletion_api_organization_deletion_cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/targets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Sites you may test
         * @description Sites the current organization may send hosted load to, verified or waiting for proof. Admins also see the token to publish.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_targets_api_organization_targets_get"];
        put?: never;
        /**
         * Add a site to verify
         * @description Add an HTTPS site and receive a one-time token to publish at /.well-known/perfagent-verification.txt. Admins and owners.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["add_target_api_organization_targets_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/targets/{target_id}/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify a site
         * @description Fetch the site's verification file once (HTTPS, no redirects, public addresses only) and mark it verified when the token is there. Admins and owners.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["verify_target_api_organization_targets__target_id__verify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/organization/targets/{target_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove a site
         * @description Stop allowing hosted load to a site. Admins and owners.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["remove_target_api_organization_targets__target_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/schedules/{plan_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read a saved regression schedule
         * @description Read the opt-in schedule and most recent dispatch status for a saved test.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["read_schedule_api_projects__project_id__schedules__plan_id__get"];
        /**
         * Schedule a saved regression test
         * @description Schedule a reviewed GitHub workload and pin the committed script and workflow configuration.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["save_schedule_api_projects__project_id__schedules__plan_id__put"];
        post?: never;
        /**
         * Disable a regression schedule
         * @description Disable future scheduled dispatches for this project test.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["delete_schedule_api_projects__project_id__schedules__plan_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/azure-pipelines": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Inspect Azure Pipelines connection
         * @description Read the connected organization, project and selectable pipelines.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["azure_connection_api_projects__project_id__azure_pipelines_get"];
        /**
         * Connect Azure Pipelines
         * @description Verify the project credential and save encrypted access for pipeline dispatch.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        put: operations["save_connection_api_projects__project_id__azure_pipelines_put"];
        post?: never;
        /**
         * Disconnect Azure Pipelines
         * @description Remove the project credential while retaining saved reports.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["disconnect_api_projects__project_id__azure_pipelines_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/azure-pipelines/branches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Azure pipeline branches
         * @description List up to 200 branches of the Azure Repos repository the selected pipeline builds.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["azure_branches_api_projects__project_id__azure_pipelines_branches_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/azure-pipelines/pools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Azure agent pools
         * @description List agent pools available to the Azure project, or a hint when the credential cannot read them.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["azure_pools_api_projects__project_id__azure_pipelines_pools_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/azure-pipelines/{plan_id}/recheck": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Recheck Azure pipeline files
         * @description Check the exported pipeline, saved script and environment on the selected Azure Repos branch.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["recheck_azure_files_api_projects__project_id__azure_pipelines__plan_id__recheck_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/azure-pipelines/{plan_id}/dispatch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Queue an Azure performance test
         * @description Run the selected branch, agent pool and committed test on Azure Pipelines.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["launch_azure_api_projects__project_id__azure_pipelines__plan_id__dispatch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan-diff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compare two plans
         * @description Lists every change between two plans in plain language (for example “Journey 'Checkout' step 3 'Create order': check added”). Used for “Changes from the AI draft” and to show an AI proposal before it is accepted. No AI; stores nothing.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["plan_diff_api_plan_diff_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan/{plan_id}/refine": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ask AI to change a plan
         * @description The AI proposes a changed plan from a plain instruction. Code then restores the target, data file and hidden values, and reviews the result. Nothing is saved: the user accepts by approving the proposed plan. Instructions that point the test at a different host are refused. Returns 503 when no AI provider is configured.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["refine_api_plan__plan_id__refine_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/improvements": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest improvements to a plan
         * @description Fixed rules, no AI: sign in once per user instead of every iteration, check the fields a step saves, send fresh values in create requests, save an id a journey creates instead of using a fixed one, and realistic pauses. Each suggestion has its `changes` and the `proposed` plan with only that change; one that would block approval is not offered. Send `load_model` to review unsaved edits. Nothing is saved.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["plan_improvements_api_plans__plan_id__improvements_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/improvements/ai": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ask AI for improvements to a plan
         * @description Up to five further improvements to how the test is built, each with a title, a reason and an `instruction`. Preview an instruction with the refine endpoint before anything changes. Nothing is saved.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["plan_improvements_ai_api_plans__plan_id__improvements_ai_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/explain": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Explain a k6 script
         * @description Reads a k6 script without running it: the requests it sends, its load and its pass rules, in plain language. When an AI provider is configured an AI summary is added; the script is redacted first.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["explain_api_scripts_explain_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/extract-plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft a plan from a k6 script
         * @description Builds an editable plan from a pasted k6 script — requests, bodies, checks, captures, pauses, load and pass rules — so it can be reviewed, verified, smoke-tested and exported. A migration fidelity report lists, side by side, which checks, pacing, data, correlation, load and pass rules were preserved, changed or are unsupported. No AI; stores nothing.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["extract_api_scripts_extract_plan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/extract-plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Turn an uploaded script into a plan
         * @description Drafts an editable plan from an uploaded k6 script. Nothing is saved: approving the proposed plan generates a PerfAgent script for the same test, and the uploaded script is kept as an earlier version. Includes the same migration fidelity report as the pasted-script endpoint.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["extract_saved_api_scripts__script_id__extract_plan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/validation/explain": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Explain validation errors
         * @description Explains each validation error in plain language with a suggested fix. Known messages are explained by rules; when an AI provider is configured it explains the rest. Stores nothing.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["explain_validation_api_validation_explain_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/diagnose": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Diagnose a failed Verify journey
         * @description Send one `journey` as `/api/preflight` returned it. The AI says whether the test, its data, the environment or the site itself is at fault, quoting the evidence. When the test is wrong and the script was generated from the plan, `proposal` is the plan change (as from refine); for an edited or imported k6 script, `script_proposal` holds the edited script `content`. `weakens` lists any way the change makes the test less strict. Nothing is saved; approve the proposed plan through generate, or save the script through edit.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["diagnose_verify_failure_api_scripts__script_id__diagnose_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/diagnose-run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Diagnose a failed smoke run
         * @description Send the `result_id` of a smoke run of this test. Its saved report (counts, status codes and failed pass rules; runs keep no replies) is diagnosed like a Verify journey, with the same `proposal`, `script_proposal` and `weakens`. Nothing is saved.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["diagnose_smoke_failure_api_scripts__script_id__diagnose_run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/github-connection/token": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify or save a GitHub token connection
         * @description Check repository and workflow access and optionally save the encrypted credential.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["check_token_connection_api_projects__project_id__github_connection_token_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/github-connection": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read GitHub App connection
         * @description Show the GitHub App availability and repository linked to this project.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["connection_status_api_projects__project_id__github_connection_get"];
        put?: never;
        /**
         * Start GitHub App authorization
         * @description Start browser authorization for a selected GitHub repository.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        post: operations["start_connection_api_projects__project_id__github_connection_post"];
        /**
         * Disconnect GitHub App repository
         * @description Remove the project repository connection and its saved workflow mappings.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["disconnect_api_projects__project_id__github_connection_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/github-connection/workflows": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List connected GitHub workflows
         * @description List active workflows from the GitHub repository linked to this project.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        get: operations["connection_workflows_api_projects__project_id__github_connection_workflows_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/github-app/callback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Complete GitHub App authorization
         * @description Validate the browser authorization and redirect to project Integrations.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        get: operations["finish_connection_api_github_app_callback_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/git-push": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read saved Git push access
         * @description Whether the project can push to its saved repository without a one-time token: through a saved token, this computer's own Git sign-in, or its GitHub token connection when that token can push. Never returns the token.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_push_access_api_projects__project_id__git_push_get"];
        /**
         * Save Git push access
         * @description Checks that an access token (`{"token": ...}`) can push to the project's saved https repository, then stores it encrypted for later pushes from this project. github.com tokens need push permission; other hosts must be in GIT_ALLOWED_HOSTS. The token is never returned. `{"method": "machine"}` instead checks that this computer's own Git sign-in (credential helper or SSH key) can push to the repository, https or SSH, and remembers to use it; no credential is stored. Local mode only.
         *
         *     **Access level:** `integrate` — talks to an outside system (Git / Jenkins) with credentials from the call.
         */
        put: operations["save_push_access_api_projects__project_id__git_push_put"];
        post?: never;
        /**
         * Remove saved Git push access
         * @description Forgets the project's saved push access. Pushes then need a one-time token again.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["remove_push_access_api_projects__project_id__git_push_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sample-project": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Whether the sample project was added
         * @description Whether the current organization already has the sample project, so the app knows whether to offer it.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["sample_project_status_api_sample_project_get"];
        put?: never;
        /**
         * Add the sample project
         * @description Add a finished example project: a checkout test of the practice shop with a smoke run and full runs for releases 1.3, 1.4 and 1.5 recorded from real runs, and 1.4 approved as the release baseline. Sends no traffic. Adds it once per organization; calling again returns the existing one. Its runs are not counted in usage. Delete it like any other project.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["add_sample_project_api_sample_project_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sample-project/practice-shop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Whether the practice shop is running
         * @description Checks only the fixed local address of the practice shop (port 8010) so the sample's test can be run again. In a hosted workspace it reports that the shop is not available.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["practice_shop_status_api_sample_project_practice_shop_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-quality": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI quality
         * @description Scores of the plan, Describe and report evaluation sets without AI (computed now), saved evaluation runs with their failed checks (`python -m perfagent.evaluation.run --save`), and AI calls, tokens and estimated cost over the last 30 days, per AI step and per test created.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["ai_quality_api_ai_quality_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/data-files": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Test data files
         * @description Every data file a test of this project uses: name, columns, rows and when it was uploaded; the tests that use it, how each hands out rows, whether its newest script has the current rows, and for 'each row once' tests the rows the latest full run needed and the rows left. Values are never returned.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_data_files_api_projects__project_id__data_files_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/data-files/{data_file_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Replace a data file's rows
         * @description Uploads new rows for a data file the project's tests use. The file keeps its name and id; the new file must parse in the same format and keep every column the tests use. Refused when tests in another project use the same file. Verified scripts keep the rows they were made with until the script is generated again.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["refresh_data_file_api_projects__project_id__data_files__data_file_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-costs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI spend
         * @description What AI calls cost this organization in one month (`month=YYYY-MM`, default this month): the total, calls, tokens and calls whose model has no known price, the monthly AI budget if one is set, the five months before, and the spend per job, model, project and the ten most expensive runs. Costs come from the AI price table.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["ai_costs_api_ai_costs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-prices": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI prices
         * @description The price table used for AI costs, in US dollars per million input and output tokens: PerfAgent's list prices and this workspace's saved changes. A model with no entry has no price; its cost is shown as unknown.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_prices_api_ai_prices_get"];
        /**
         * Save AI prices
         * @description Replace this workspace's saved price entries (`prices`: model name or `provider:model` to `[input, output]` dollars per million tokens). List prices stay underneath. Local workspaces only; in hosted workspaces the operator edits `ai-prices.json`.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        put: operations["put_prices_api_ai_prices_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI settings
         * @description The model and fallback for each AI job (planning, describe, reports, review), and every supported provider: whether it is used, whether what it needs is set, and the address it calls. Keys are never returned. Admins only.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["ai_settings_api_ai_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-cache": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Clear the AI reply cache
         * @description Forget this organization's stored AI replies, so the next explanation, report narrative or suggestion asks the model again. Admins only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["clear_cache_api_ai_cache_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ai-settings/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test an AI model
         * @description Send one short request to a model set for a job or as a fallback (`model`, as `provider:model`), through the same guardrails and AI budget as other calls. Answers whether it connected, how long it took, and on failure a plain reason without the provider's error text. Admins only.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["test_model_api_ai_settings_test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health check
         * @description Whether the app is up and can reach its database, which database is in use (SQLite or Postgres) and whether its tables are up to date. Returns 503 if the database cannot be reached. Suitable as a container health check.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/workspace/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Workspace session mode
         * @description Reports whether the current workspace request was authenticated by the managed gateway.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["workspace_session_api_workspace_session_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/tools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Supported load tools
         * @description The load tools a script can be generated for, k6 first. `details` says, per tool, whether it is the primary tool, whether PerfAgent can run it, and whether its output is experimental, with a plain-language list of known gaps.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["tools_api_tools_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Audit log
         * @description Recent actions — plans created, scripts generated, runs started, pushes to Git — with when, on what, and the tokens spent.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_audit_api_audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/usage/total": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI usage so far
         * @description Total tokens and a rough cost across all AI calls.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["usage_total_api_usage_total_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/traces": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * AI call traces
         * @description One record per AI call: which step made it, the model, tokens, time taken, whether it succeeded and how many values were redacted. For debugging and cost review; prompts are stored redacted.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_traces_api_traces_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List saved runs and optionally active runs
         * @description Returns saved reports, newest first. In local mode, include_active adds run checkpoints in the same project scope.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_runs_api_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/home/queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Home work items
         * @description Read recent results, runs to fix, unapproved drafts, Git differences and push failures in readable projects.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["home_queue_api_home_queue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sla": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List SLA profiles
         * @description The saved sets of pass/fail thresholds.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_sla_api_sla_get"];
        put?: never;
        /**
         * Save an SLA profile
         * @description Saves a named set of thresholds so it can be applied to other plans.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["create_sla_api_sla_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sla/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Where pass-rule sets are used
         * @description For each saved set, the tests whose pass rules include it (all or part) and whether each test's latest finished full run meets the set, judged from the values the run measured. Reads stored data only; no AI.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["sla_usage_api_sla_usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sla/{sla_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete an SLA profile
         * @description Removes a saved SLA profile. Plans that already use its thresholds are not changed.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        delete: operations["delete_sla_api_sla__sla_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/trend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Trend across runs of a plan
         * @description The key metrics of a plan's recent runs, oldest to newest, for the trend chart.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["runs_trend_api_runs_trend_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{result_id}/saved-report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Reopen a saved report
         * @description A previously saved report, exactly as it was produced.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_saved_report_api_runs__result_id__saved_report_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{result_id}/ask": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ask about this run
         * @description Answer a plain question about one saved run (pass rules, speed, errors, load, the previous run) from its report. With AI, an answer that quotes a number not in the run is replaced by the report's own answer. Nothing is saved.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["ask_about_run_api_runs__result_id__ask_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{result_id}/next-experiment": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create the suggested follow-up test
         * @description Create the report's proposed follow-up experiment as a new draft test with changed load steps. Nothing runs until it is reviewed and approved.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["create_next_experiment_api_runs__result_id__next_experiment_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/guided-post/notes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest settings from test notes
         * @description Extracts possible response and workload settings from redacted notes for the tester to confirm.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["suggest_guided_post_notes_api_guided_post_notes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/guided-post/columns": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Inspect a guided dataset
         * @description Validates a data file and returns only column names and a row count.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["guided_post_columns_api_guided_post_columns_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/describe/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Read a cURL command or OpenAPI specification
         * @description Parses a request locally without sending target traffic.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["describe_import_api_describe_import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/describe/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest a journey from notes and the site's API description
         * @description Reads the tester's notes with an optional API file. Without a file it looks for an API description on the project's own site only (at most four read-only GETs to well-known paths). Picks, orders and wires the requests the notes describe. Sends no test traffic.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["describe_read_api_projects__project_id__describe_read_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/describe/sample": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send one confirmed request
         * @description Sends one request to the project's site address and reports HTTP status and JSON field names.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["describe_sample_api_projects__project_id__describe_sample_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/describe/try-request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Try one request
         * @description Sends one request (`target`, `method` GET/POST/PUT/PATCH/HEAD/OPTIONS, `path`, `query`, `headers`, `body`, optional `data_row` for ${column} values) once, only with `confirmed: true`: no redirects, proxies or retries, 10 seconds at most. Returns the request as sent and the start of the reply (8 KB), with secret headers and fields, data-file values and personal data hidden, plus the reply's JSON `fields` for checks. DELETE is not sent. Local workspaces only. Nothing is saved.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["describe_try_request_api_describe_try_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/guided-post": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft a guided POST test
         * @description Compiles explicit request fields and optional datasets into a local draft for approval. Sends no traffic.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["guided_post_api_projects__project_id__guided_post_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Upload a test-data file
         * @description Uploads a CSV, TSV, TXT, JSON or JSONL file of real values (e.g. user names, branch codes), checks it and stores it. Only the column NAMES are ever shown to the AI; the values stay in the database for the run.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["upload_data_api_data_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data/{data_file_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Describe an uploaded data file
         * @description The columns, row count and first rows of a stored data file, so the UI can show what is available to map into requests.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_data_file_api_data__data_file_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/import-endpoints": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import endpoints from a spec
         * @description Reads an uploaded OpenAPI/Swagger file, Postman collection, HAR capture, JMeter test plan (.jmx) or curl commands (pasted text sent as a .curl or .txt file) and returns the endpoints found, so they need not be typed. Nothing is stored and no AI is involved. Sign-in headers from curl and JMeter are returned in `secret_headers`, with `secret_headers_shown` masked for display. Supported OpenAPI JSON success responses include a structural check in `assertions`.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["import_endpoints_api_api_import_endpoints_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/transactions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Find the main transactions and the traffic mix
         * @description Reads an access log, JSON log lines, the aggregate CSV or a HAR file (as text), matches requests to the API's routes, ignores health checks, static files and helpers, groups routes into plain transactions (browse, search, buy, check an order, account), finds the busiest minute and hour, and gives each transaction's share. With an explored journey it builds one journey per transaction with only the steps it needs. Only method, route, status and time are read; nothing is stored.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["api_transactions_api_transactions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft a plan from the form
         * @description The AI drafts a plan (journeys, weights, think times, thresholds) from the target, goal, load size and endpoints given. Code then forces the target, the load shape and sane thresholds. The plan is saved and returned for review. With `draft_id` (a saved test in the same project) the test is updated in place as a new revision and keeps its name; send `base_revision` to refuse (409) when it changed elsewhere. A re-draft is refused (409) while a run of the test is in progress, and returns 404 when the test is not in this project. Earlier scripts and runs keep the revision they used; the new revision needs approval before it runs.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["create_plan_api_plan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/dynamize": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest a source for each body field
         * @description The AI looks at a request body and proposes, field by field, which values should come from the data file, which should be generated fresh per request and which should stay fixed. Returns the body with ${...} placeholders for the user to review; it does not change the plan.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["dynamize_api_dynamize_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/suggest-checks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest response checks
         * @description The AI proposes checks (status, body contains, JSON field values) from a sample response pasted by the user. The sample is redacted before the AI sees it. Nothing is added to the plan until the user accepts.
         *
         *     **Access level:** `read` — only reads stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        post: operations["suggest_checks_api_suggest_checks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan-review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Check a plan before approval
         * @description Return review findings (errors block approval) for an edited plan. Stores nothing.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["plan_review_api_plan_review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan-criteria/suggest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest evidence for a requirement
         * @description Match one business requirement to response checks, pass rules or the traffic target already in the plan. Deterministic; adds nothing and stores nothing.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["suggest_criterion_links_api_plan_criteria_suggest_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/load-profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Build the load shape
         * @description Turns a test type (ramp, spike, soak, stress), a peak number of users and a duration into the list of load stages. Pure calculation — the same inputs always give the same shape, and no AI is involved. Used when the size of a plan is changed during review.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["load_profile_api_load_profile_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/request-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Preview the requests that will be sent
         * @description Fills each step of a plan with real rows of the data file and sample generated values, and returns the first few requests exactly as they would be sent. Also lists any ${name} that has no source. Nothing is sent to the target and no AI is involved.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["request_preview_api_request_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plan/{plan_id}/generate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve a plan and generate its script
         * @description Renders the (possibly edited) plan to a script for k6, Locust, JMeter or Gatling, attaching the data file and custom headers. Generation is deterministic — no AI. This is the human approval step: the edited plan is saved as the approved one.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["generate_api_plan__plan_id__generate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List saved plans
         * @description Saved plans, newest first, with target, goal, script count, and the latest stored report when available.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["list_plans_api_plans_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/rule-suggestions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Suggest pass rules from earlier runs
         * @description p95, p99 and error-rate limits suggested from this test's last full runs (at least three; smoke, stopped and sample runs are left out), each with the range it is based on and the rule the test has now. Nothing is saved.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["plan_rule_suggestions_api_plans__plan_id__rule_suggestions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/plan-from-result": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft a test from an imported result
         * @description For a report-only test that holds an imported k6, JMeter, Gatling or Locust result: creates a new test in the same project whose requests are the result's request names that state a path (GET /api/cart, /login or a full URL), weighted by how often each ran, with the success statuses seen and a load at the measured throughput. Other names are returned in `unmatched` to add in Review. No AI and no traffic.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["plan_from_imported_result_api_plans__plan_id__plan_from_result_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}/capacity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Capacity from past runs
         * @description Every load stage of this test's finished full runs (last 40) that was measured and judged against its whole-test p95 and error-rate rules: load, throughput, p95, error rate and whether it stayed within the rules. Also the highest load proven within the rules, the lowest load that broke them, and whether a lower load failed in another run. Nothing is extrapolated; no AI.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["plan_capacity_api_plans__plan_id__capacity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/plans/{plan_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Open a saved plan
         * @description One saved plan with its full contents and the scripts generated from it.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["get_plan_api_plans__plan_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Download a script
         * @description The script as a file.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["download_script_api_scripts__script_id__download_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/explore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Explore an API and build a working journey
         * @description Sends the imported endpoints one request at a time, reads each reply, fixes what it can (sign-in first, a missing header or query parameter, duplicates, requests that must wait for others) and keeps returned IDs. Reads are always allowed; other writes only on test or staging sites when allowed; deletes and resets are never sent; at most 60 requests. Passwords and tokens are masked in the record.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["api_explore_api_explore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/preflight": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify k6 journeys or check plan endpoints
         * @description Exercises each journey of a saved k6 script once with a single virtual user. Using a plan directly checks endpoint reachability.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["api_preflight_api_preflight_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Check a script without running it
         * @description Asks k6 to load the script and its options (`k6 inspect`). Catches syntax errors and bad options. No request is sent to the target.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        post: operations["api_validate_script_api_scripts__script_id__validate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/edit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Save an edited script version
         * @description Keeps the source plan, environment and frozen data with the edited content.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["edit_script_api_scripts__script_id__edit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/upload": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Use your own script
         * @description Stores a hand-written or existing k6 script so it can be validated and run, skipping planning.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["upload_script_api_scripts_upload_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/run/available": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Is the load engine ready
         * @description Whether k6 is present or can be fetched automatically on the first run.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_available_api_run_available_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Execution readiness checklist
         * @description Check frozen inputs, engine availability, planned load and the latest verification of this version without sending traffic.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["execution_readiness_api_scripts__script_id__readiness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/scripts/{script_id}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start a run
         * @description Starts the script with k6 and returns at once. The run continues in the background; poll the run for live metrics. This sends real load to the target.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["run_script_api_scripts__script_id__run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Live status of a run
         * @description The run's status and the metrics measured so far (requests, error rate, throughput, percentiles), all computed in code from k6's raw output, plus the recent log lines.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_status_api_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/projects/{project_id}/runs/recover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Recover interrupted project runs
         * @description Save partial reports from expired local checkpoints. Recovery never starts or stops load.
         *
         *     **Access level:** `write` — creates or changes stored data.
         */
        post: operations["recover_interrupted_runs_api_projects__project_id__runs_recover_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Stop a run
         * @description Stops a run in progress. The metrics measured up to that point are kept.
         *
         *     **Access level:** `run` — sends real requests or load to the system under test.
         */
        post: operations["run_stop_api_runs__run_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Report of a finished run
         * @description The pass/fail verdict (decided in code against the plan's thresholds), the diagnosis, the comparison with the previous run of the same plan, and a short summary written by the AI from those numbers (checked so it cannot cite a figure that was not measured). The report is saved.
         *
         *     **Access level:** `write` — creates or changes stored data.
         *
         *     **Uses AI:** yes — spends tokens; inputs are redacted first.
         */
        get: operations["run_report_api_runs__run_id__report_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/logs/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Download a run's logs
         * @description k6's output for the run — threshold crossings, the checks summary and the script's own console messages — as a text file. Works for a live run and for a saved one.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_logs_download_api_runs__run_id__logs_download_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/report/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Download the report
         * @description The full report as a self-contained HTML file.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_report_download_api_runs__run_id__report_download_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * One-page summary for the client
         * @description Answer first, in plain words: the headline and reasons, key numbers, how much load the site held, the slowest requests, each requirement's outcome and what to test next. Prints on one A4 page (Save as PDF in any browser). Optional `client` names who it is prepared for; the project name is used otherwise.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_client_summary_api_runs__run_id__summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/guardrails": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Guardrail report
         * @description What the guardrails did on the AI calls for this run and the test it ran: how many values of each kind were hidden before the AI saw them, text in imported files or pages that tried to give the AI instructions (quoted as data and flagged), hosts removed from replies because you had not given them, and calls refused for size. Hidden values are never returned, only their counts.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["run_guardrails_api_runs__run_id__guardrails_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Prometheus metrics
         * @description Live run metrics in Prometheus text format for a Prometheus server to scrape and Grafana to chart. Deterministic; no AI. Series are grouped by scenario, environment and load tool; per-run detail lives in the run history, not here.
         *
         *     **Access level:** `read` — only reads stored data.
         */
        get: operations["metrics_api_metrics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AcceptIn */
        AcceptIn: {
            /** Token */
            token: string;
        };
        /** AskRunBody */
        AskRunBody: {
            /** Question */
            question: string;
        };
        /**
         * Assertion
         * @description A check on a step's response — validates content, not just the status code.
         *
         *     kind:
         *       status        — the HTTP status code (value = expected code, e.g. 200)
         *       json_path     — a field in the JSON body (path = dotted field, value = expected)
         *       body_contains — the response body contains the given text (value = text)
         *     op: eq | ne | contains | gt | lt | exists (exists checks whether a JSON field is present)
         */
        Assertion: {
            /**
             * Kind
             * @description status | json_path | body_contains | not_contains | response_time | json_shape
             */
            kind: string;
            /**
             * Op
             * @description eq | ne | contains | gt | lt | exists
             * @default eq
             */
            op?: string;
            /**
             * Path
             * @description For json_path: dotted field, e.g. 'data.id'.
             * @default
             */
            path?: string;
            /**
             * Value
             * @description Expected value (as text).
             * @default
             */
            value?: string;
        };
        /** AttachBody */
        AttachBody: {
            /** Project Id */
            project_id: string;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
        };
        /** AzureConnection */
        AzureConnection: {
            /** Url */
            url?: string | null;
            /** Organization */
            organization?: string | null;
            /** Project */
            project?: string | null;
            /**
             * Token
             * Format: password
             */
            token: string;
        };
        /** AzureFileCheck */
        AzureFileCheck: {
            /** Pipeline */
            pipeline: number;
            /** Ref */
            ref: string;
            /** Test */
            test: string;
            /** Publisher */
            publisher: string;
            /** Script Id */
            script_id?: string | null;
        };
        /** AzureLaunch */
        AzureLaunch: {
            /** Pipeline */
            pipeline: number;
            /** Ref */
            ref: string;
            /** Test */
            test: string;
            /** Publisher */
            publisher: string;
            /** Pool */
            pool: string;
            /**
             * Parts
             * @description Machines to split the load over.
             * @default 1
             */
            parts?: number;
        };
        /** Body_describe_import_api_describe_import_post */
        Body_describe_import_api_describe_import_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /** Body_describe_read_api_projects__project_id__describe_read_post */
        Body_describe_read_api_projects__project_id__describe_read_post: {
            /**
             * Notes
             * @default
             */
            notes?: string;
            /**
             * Url
             * @default
             */
            url?: string;
            /** File */
            file?: string | null;
        };
        /** Body_describe_sample_api_projects__project_id__describe_sample_post */
        Body_describe_sample_api_projects__project_id__describe_sample_post: {
            /** Design */
            design: string;
            /**
             * Confirmed
             * @default false
             */
            confirmed?: boolean;
            /** File A */
            file_a?: string | null;
            /** File B */
            file_b?: string | null;
            /** Draft Id */
            draft_id?: string | null;
        };
        /** Body_guided_post_api_projects__project_id__guided_post_post */
        Body_guided_post_api_projects__project_id__guided_post_post: {
            /** Test Name */
            test_name: string;
            /** Design */
            design: string;
            /** File A */
            file_a?: string | null;
            /** File B */
            file_b?: string | null;
            /** Draft Id */
            draft_id?: string | null;
            /** Base Revision */
            base_revision?: string | null;
        };
        /** Body_guided_post_columns_api_guided_post_columns_post */
        Body_guided_post_columns_api_guided_post_columns_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /** Body_import_ci_result_api_projects__project_id__ci_results_post */
        Body_import_ci_result_api_projects__project_id__ci_results_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /** Plan Id */
            plan_id: string;
            /** Target */
            target: string;
            /** Environment */
            environment: string;
            /** Release */
            release: string;
            /**
             * Pipeline Url
             * @default
             */
            pipeline_url?: string;
        };
        /** Body_import_endpoints_api_api_import_endpoints_post */
        Body_import_endpoints_api_api_import_endpoints_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /** Body_import_k6_result_artifact_api_projects__project_id__imported_results_post */
        Body_import_k6_result_artifact_api_projects__project_id__imported_results_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
            /** Target */
            target: string;
            /** Environment */
            environment: string;
            /** Release */
            release: string;
            /**
             * Pipeline Url
             * @default
             */
            pipeline_url?: string;
        };
        /** Body_publish_ci_result_api_ci_publishers__publisher_id__results_post */
        Body_publish_ci_result_api_ci_publishers__publisher_id__results_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /** Release */
            release: string;
            /**
             * Pipeline Url
             * @default
             */
            pipeline_url?: string;
            /**
             * Workload
             * @default
             */
            workload?: string;
        };
        /** Body_refresh_data_file_api_projects__project_id__data_files__data_file_id__post */
        Body_refresh_data_file_api_projects__project_id__data_files__data_file_id__post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /** Body_upload_data_api_data_post */
        Body_upload_data_api_data_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /**
         * BrowserPage
         * @description A page on the target that a browser opens and times (largest paint, first paint,
         *     first byte, layout shift). The path is joined to the target address at run time.
         */
        BrowserPage: {
            /**
             * Name
             * @description Short page name, also used in reports and pass rules.
             */
            name: string;
            /**
             * Path
             * @description Path on the target, for example /shop.
             */
            path: string;
            /**
             * Wait For
             * @description Optional CSS selector to wait for.
             * @default
             */
            wait_for?: string;
        };
        /**
         * BrowserPlan
         * @description Pages timed in a real browser while the API load runs (k6 browser, local runs only).
         */
        BrowserPlan: {
            /** Pages */
            pages: components["schemas"]["BrowserPage"][];
            /**
             * Vus Per Page
             * @default 1
             */
            vus_per_page?: number;
            /**
             * Think Seconds
             * @default 3
             */
            think_seconds?: number;
            /**
             * Timeout Seconds
             * @default 30
             */
            timeout_seconds?: number;
        };
        /**
         * ChatBuildBody
         * @description What the test must prove, picked next to the conversation (optional).
         */
        ChatBuildBody: {
            /** Test Intent */
            test_intent?: ("release" | "peak" | "breaking_point" | "spike" | "endurance" | "rate_limit" | "smoke") | null;
        };
        /** ChatMessageBody */
        ChatMessageBody: {
            /** Message */
            message: string;
            /**
             * Collection Text
             * @default
             */
            collection_text?: string;
            /** Project Id */
            project_id?: string | null;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
        };
        /** CiPublisherBody */
        CiPublisherBody: {
            /** Name */
            name: string;
            /**
             * Provider
             * @enum {string}
             */
            provider: "azure" | "github" | "gitlab" | "jenkins" | "custom";
            /** Plan Id */
            plan_id: string;
            /** Target */
            target: string;
            /** Environment */
            environment: string;
        };
        /**
         * ClientCredentialsAuth
         * @description Sign in with OAuth2 client credentials, and get a new token before the old one expires.
         *
         *     Each virtual user asks token_url for a token (grant_type=client_credentials), keeps it in
         *     the variable `var` (use it as ${token}), and asks again `refresh_before_seconds` before it
         *     expires (from the response's expires_in). With add_header, every request sends
         *     'Authorization: Bearer <token>'. client_secret is a secret: it is masked in Review, in run
         *     logs and in exports (an exported script reads it from PERF_OAUTH_CLIENT_SECRET).
         */
        ClientCredentialsAuth: {
            /**
             * Kind
             * @default client_credentials
             * @constant
             */
            kind?: "client_credentials";
            /**
             * Token Url
             * @description Token endpoint: a path on the target (/oauth/token) or a full URL.
             */
            token_url: string;
            /** Client Id */
            client_id: string;
            /** Client Secret */
            client_secret: string;
            /**
             * Scope
             * @default
             */
            scope?: string;
            /**
             * Send Credentials
             * @description 'body' sends client_id and client_secret as form fields; 'basic' sends them in an HTTP Basic Authorization header.
             * @default body
             * @enum {string}
             */
            send_credentials?: "body" | "basic";
            /**
             * Token Field
             * @default access_token
             */
            token_field?: string;
            /**
             * Expires Field
             * @default expires_in
             */
            expires_field?: string;
            /**
             * Default Lifetime Seconds
             * @description Token lifetime to assume when the response does not say.
             * @default 300
             */
            default_lifetime_seconds?: number;
            /**
             * Refresh Before Seconds
             * @default 30
             */
            refresh_before_seconds?: number;
            /**
             * Var
             * @description Saved-value name, usable as ${token}.
             * @default token
             */
            var?: string;
            /**
             * Add Header
             * @description Send 'Authorization: Bearer <token>' with every request.
             * @default true
             */
            add_header?: boolean;
        };
        /** ConnectBody */
        ConnectBody: {
            /** Repository */
            repository: string;
        };
        /** CriterionSuggestBody */
        CriterionSuggestBody: {
            load_model: components["schemas"]["LoadModel"];
            /** Text */
            text: string;
        };
        /** DataFile */
        DataFile: {
            /** Data File Id */
            data_file_id?: string | null;
            /**
             * Filename
             * @description e.g. 'users.csv'.
             */
            filename: string;
            /** Fields */
            fields: string[];
            /**
             * Row Count
             * @default 0
             */
            row_count?: number;
            /**
             * Source Format
             * @default csv
             */
            source_format?: string;
            /**
             * Row Mode
             * @description How rows are handed to requests: 'random' (any row, repeats possible), 'sequential' (in file order, starting again at the top) or 'unique' (each row once; the test stops when rows run out).
             * @default random
             */
            row_mode?: string;
        };
        /** DeleteIn */
        DeleteIn: {
            /** Confirm */
            confirm: string;
        };
        /**
         * DetectedCorrelation
         * @description A value this endpoint sends that came from an earlier response.
         *
         *     Found by an importer (a HAR response value reused in a later request, or a Postman
         *     test script that saves a response field). The endpoint's path/body already carry
         *     ``${var}``; the planner adds the matching capture on the earlier request.
         */
        DetectedCorrelation: {
            /** Var */
            var: string;
            from_method: components["schemas"]["HttpMethod"];
            /** From Path */
            from_path: string;
            /**
             * Source
             * @default json
             * @enum {string}
             */
            source?: "json" | "header";
            /**
             * Source Path
             * @description JSON field (dotted) or header name in the earlier response.
             */
            source_path: string;
            /**
             * Used In
             * @default path
             * @enum {string}
             */
            used_in?: "path" | "body" | "header";
            /**
             * Field
             * @description Body field or header name the value is sent in.
             * @default
             */
            field?: string;
            /**
             * Header Value
             * @description Header value with the placeholder, e.g. 'Bearer ${token}'.
             */
            header_value?: string | null;
        };
        /** DiagnoseBody */
        DiagnoseBody: {
            /** Journey */
            journey: {
                [key: string]: unknown;
            };
        };
        /** DiagnoseRunBody */
        DiagnoseRunBody: {
            /** Result Id */
            result_id: string;
        };
        /** DynamizeBody */
        DynamizeBody: {
            /** Body */
            body: {
                [key: string]: unknown;
            };
            /** Data File Id */
            data_file_id?: string | null;
        };
        /** EditScriptBody */
        EditScriptBody: {
            /** Content */
            content: string;
        };
        /**
         * EndpointSpec
         * @description One endpoint the user wants covered.
         *
         *     The evidence fields (expected_statuses onwards) are optional and come from an
         *     import: they let the planner add real checks, captures and weights instead of
         *     guessing. Plans drafted without them behave exactly as before.
         */
        EndpointSpec: {
            /** @default GET */
            method?: components["schemas"]["HttpMethod"];
            /** Path */
            path: string;
            /** Description */
            description?: string | null;
            /** Example Body */
            example_body?: {
                [key: string]: unknown;
            } | null;
            /** Assertions */
            assertions?: components["schemas"]["Assertion"][] | null;
            /** Headers */
            headers?: {
                [key: string]: string;
            };
            /** Query Params */
            query_params?: {
                [key: string]: string;
            };
            /** Body Format */
            body_format?: ("json" | "form" | "multipart" | "raw") | null;
            /**
             * Raw Body
             * @default
             */
            raw_body?: string;
            /**
             * Content Type
             * @default
             */
            content_type?: string;
            /** Files */
            files?: components["schemas"]["FilePart"][];
            /**
             * Extract
             * @description Values to capture from this response, as imported (e.g. a JMeter extractor).
             */
            extract?: components["schemas"]["Extract"][] | null;
            /** Evidence Source */
            evidence_source?: ("openapi" | "postman" | "har") | null;
            /** Expected Statuses */
            expected_statuses?: number[] | null;
            /** Response Fields */
            response_fields?: string[] | null;
            /** Call Count */
            call_count?: number | null;
            /** Correlations */
            correlations?: components["schemas"]["DetectedCorrelation"][] | null;
        };
        /** ExecutorOptions */
        ExecutorOptions: {
            /**
             * Executor
             * @enum {string}
             */
            executor: "constant-vus" | "ramping-arrival-rate" | "shared-iterations" | "per-vu-iterations";
            /** Iterations */
            iterations?: number | null;
            /**
             * Start Rate
             * @default 0
             */
            start_rate?: number;
            /** Rate Stages */
            rate_stages?: components["schemas"]["RateStage"][];
        };
        /** ExplainScriptBody */
        ExplainScriptBody: {
            /** Script */
            script: string;
            /**
             * Kind
             * @default k6
             */
            kind?: string;
        };
        /** ExploreEndpoint */
        ExploreEndpoint: {
            /** Method */
            method: string;
            /** Path */
            path: string;
            /** Example Body */
            example_body?: {
                [key: string]: unknown;
            } | unknown[] | null;
            /**
             * Description
             * @default
             */
            description?: string;
            /** Query Params */
            query_params?: {
                [key: string]: string;
            };
            /** Headers */
            headers?: {
                [key: string]: string;
            };
        };
        /** ExploreRequest */
        ExploreRequest: {
            /** Target Base Url */
            target_base_url: string;
            /** Endpoints */
            endpoints: components["schemas"]["ExploreEndpoint"][];
            /**
             * Account
             * @description Test account fields, e.g. email and password.
             */
            account?: {
                [key: string]: string;
            };
            /**
             * Account Columns
             * @description Account fields that are columns of the test's data file; the journey uses ${column} for them.
             */
            account_columns?: string[];
            /**
             * Site Kind
             * @default test
             * @enum {string}
             */
            site_kind?: "test" | "staging" | "production";
            /**
             * Allow Writes
             * @default false
             */
            allow_writes?: boolean;
            /** Headers */
            headers?: {
                [key: string]: string;
            };
            /**
             * Data File Id
             * @description Sign in with the first row of this uploaded data file when no account is typed.
             */
            data_file_id?: string | null;
        };
        /** ExportBody */
        ExportBody: {
            /**
             * Framework Name
             * @description Framework folder name, e.g. 'payments-perf'
             * @default
             */
            framework_name?: string;
            /**
             * Test Name
             * @description Test folder name, e.g. 'checkout-peak'
             * @default
             */
            test_name?: string;
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /** Git Token */
            git_token?: string | null;
            /** Ci */
            ci?: string[];
            /**
             * Include Data
             * @default false
             */
            include_data?: boolean;
            /** Data File Id */
            data_file_id?: string | null;
            /** Commit Message */
            commit_message?: string | null;
        };
        /**
         * Extract
         * @description Capture a value from a step's response into a variable for later steps.
         *
         *     var  — the variable name; later steps reference it as ${var}
         *     source — where to read from: 'json' (a field path in the JSON body)
         *     path — for json: a dotted field path, e.g. 'token' or 'data.id'
         */
        Extract: {
            /**
             * Var
             * @description Variable name, usable later as ${var}.
             */
            var: string;
            /**
             * Source
             * @description Where to read from: 'json' (body field), 'header', 'cookie', or 'regex'.
             * @default json
             */
            source?: string;
            /**
             * Path
             * @description json: dotted path, supports arrays e.g. 'data[0].id'; header: the header name e.g. 'X-Auth-Token'; cookie: the cookie name e.g. 'session'; regex: a pattern with one capture group, e.g. 'token=([A-Za-z0-9]+)'.
             */
            path: string;
            /**
             * Pick
             * @description json only: 'value' saves the field at path; 'random' treats path as a list (empty path = the whole body) and saves a random item from it.
             * @default value
             * @enum {string}
             */
            pick?: "value" | "random";
            /**
             * Item Field
             * @description With pick='random': the field to save from the chosen item, e.g. 'id'. Empty saves the whole item.
             * @default
             */
            item_field?: string;
            /**
             * Inferred
             * @description True when PerfAgent guessed this capture from names alone, with no sample response or API description to confirm the field. Review asks to confirm it.
             * @default false
             */
            inferred?: boolean;
        };
        /** ExtractPlanBody */
        ExtractPlanBody: {
            /** Script */
            script: string;
            /**
             * Target Base Url
             * @default
             */
            target_base_url?: string;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
            /**
             * Kind
             * @default k6
             */
            kind?: string;
        };
        /**
         * FilePart
         * @description One file sent in a multipart/form-data body (an upload such as a receipt).
         *
         *     The file's content travels inside the plan: plain text, or base64 for binary files
         *     such as a small PNG. The generated k6 script sends it with ``http.file``.
         */
        FilePart: {
            /**
             * Field
             * @description Form field name the server reads the file from.
             * @default file
             */
            field?: string;
            /**
             * Filename
             * @default upload.txt
             */
            filename?: string;
            /**
             * Content Type
             * @default application/octet-stream
             */
            content_type?: string;
            /**
             * Content
             * @description The file content: text, or base64 when encoding is 'base64'.
             * @default
             */
            content?: string;
            /**
             * Encoding
             * @default text
             * @enum {string}
             */
            encoding?: "text" | "base64";
        };
        /** GenerateBody */
        GenerateBody: {
            /**
             * Tool
             * @default k6
             */
            tool?: string;
            load_model?: components["schemas"]["LoadModel"] | null;
            /** Data File Id */
            data_file_id?: string | null;
            /** Data Row Mode */
            data_row_mode?: string | null;
            /** Headers */
            headers?: {
                [key: string]: string;
            } | null;
            /**
             * Approved From
             * @default review
             * @enum {string}
             */
            approved_from?: "review" | "verify_fix";
        };
        /** GitSource */
        GitSource: {
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /** Git Token */
            git_token?: string | null;
        };
        /**
         * GrpcStep
         * @description A gRPC call. The method is the step's path (/package.Service/Method). k6 finds the
         *     method through server reflection, or from `proto` (the service's .proto file) when it is set.
         *     The call goes to the target's host, on `port` if set.
         *
         *     streaming: none = one request and one reply; server = one request (`message`), many replies;
         *     client = many requests (`messages`), one reply; both = many requests and many replies.
         */
        GrpcStep: {
            /**
             * Streaming
             * @default none
             * @enum {string}
             */
            streaming?: "none" | "server" | "client" | "both";
            /**
             * Message
             * @description Request message as JSON; may use ${name}.
             */
            message?: {
                [key: string]: unknown;
            };
            /**
             * Messages
             * @description Messages a client or two-way stream sends, in order.
             */
            messages?: {
                [key: string]: unknown;
            }[];
            /**
             * Listen Seconds
             * @description Server or two-way stream: stop listening after this long and count the call as passed.
             */
            listen_seconds?: number | null;
            /**
             * Min Replies
             * @description Server or two-way stream: replies needed to pass.
             */
            min_replies?: number | null;
            /**
             * Metadata
             * @description gRPC metadata (lowercase keys).
             */
            metadata?: {
                [key: string]: string;
            };
            /**
             * Port
             * @description gRPC port; empty = the target's port.
             */
            port?: number | null;
            /**
             * Timeout Seconds
             * @default 10
             */
            timeout_seconds?: number;
            /**
             * Expect Status
             * @default OK
             * @enum {string}
             */
            expect_status?: "OK" | "CANCELLED" | "UNKNOWN" | "INVALID_ARGUMENT" | "DEADLINE_EXCEEDED" | "NOT_FOUND" | "ALREADY_EXISTS" | "PERMISSION_DENIED" | "RESOURCE_EXHAUSTED" | "FAILED_PRECONDITION" | "ABORTED" | "OUT_OF_RANGE" | "UNIMPLEMENTED" | "INTERNAL" | "UNAVAILABLE" | "DATA_LOSS" | "UNAUTHENTICATED";
            /** @description A reply field that must have a value. */
            expect?: components["schemas"]["WsExpect"] | null;
            /**
             * Proto
             * @description The service's .proto file (one file, up to 256 KB), for services without server reflection.
             * @default
             */
            proto?: string;
        };
        /** GuidedNotesBody */
        GuidedNotesBody: {
            /** Notes */
            notes: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * HttpMethod
         * @enum {string}
         */
        HttpMethod: "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS";
        /** ImprovementsBody */
        ImprovementsBody: {
            load_model?: components["schemas"]["LoadModel"] | null;
        };
        /** InvitationIn */
        InvitationIn: {
            /** Email */
            email: string;
            /**
             * Role
             * @default member
             */
            role?: string;
        };
        JsonValue: unknown;
        /** LaunchBody */
        LaunchBody: {
            /**
             * Release
             * @default
             */
            release?: string;
            /**
             * Parts
             * @description Machines to split the load over.
             * @default 1
             */
            parts?: number;
            /** Expected Mapping */
            expected_mapping?: string | null;
            /** Expected Commit */
            expected_commit?: string | null;
            /** Script Id */
            script_id?: string | null;
        };
        /** LimitsIn */
        LimitsIn: {
            /** Max Runs Per Month */
            max_runs_per_month?: number | null;
            /** Max Virtual Users */
            max_virtual_users?: number | null;
            /** Max Requests Per Second */
            max_requests_per_second?: number | null;
            /** Max Run Seconds */
            max_run_seconds?: number | null;
            /** Max Ai Cost Usd Per Month */
            max_ai_cost_usd_per_month?: number | null;
        };
        /** LoadModel */
        LoadModel: {
            /**
             * Test Name
             * @default
             */
            test_name?: string;
            /**
             * Script Filename
             * @default
             */
            script_filename?: string;
            /** Target Base Url */
            target_base_url: string;
            /** Scenarios */
            scenarios: components["schemas"]["Scenario"][];
            load_profile: components["schemas"]["LoadProfile"];
            /** Thresholds */
            thresholds?: components["schemas"]["Threshold"][];
            data_file?: components["schemas"]["DataFile"] | null;
            /** Guided Post Bindings */
            guided_post_bindings?: {
                [key: string]: {
                    [key: string]: string;
                };
            } | null;
            /** Guided Post Revision */
            guided_post_revision?: string | null;
            /** Success Criteria */
            success_criteria?: components["schemas"]["SuccessCriterion"][];
            /** Test Intent */
            test_intent?: ("release" | "peak" | "breaking_point" | "spike" | "endurance" | "rate_limit" | "smoke") | null;
            /** Headers */
            headers?: {
                [key: string]: string;
            };
            /** @description Optional sign-in helper that fetches and refreshes a token. */
            auth?: components["schemas"]["ClientCredentialsAuth"] | null;
            /**
             * Environment
             * @description Environment label (dev/staging/prod).
             * @default
             */
            environment?: string;
            /**
             * Insecure Tls
             * @description Skip TLS verification (test hosts only).
             * @default false
             */
            insecure_tls?: boolean;
            /**
             * Request Timeout Seconds
             * @description How long one request may take before it is counted as failed. Defaults to 60 seconds.
             */
            request_timeout_seconds?: number | null;
            /** @description Optional pages timed in a real browser while the load runs. */
            browser?: components["schemas"]["BrowserPlan"] | null;
        };
        /** LoadProfile */
        LoadProfile: {
            /** @default ramp */
            type?: components["schemas"]["LoadProfileType"];
            /** Stages */
            stages: components["schemas"]["Stage"][];
            /**
             * Arrival Rate
             * @description Constant arrival numerator. HTTP rate goals use a time unit of one second per request in the journey.
             */
            arrival_rate?: number | null;
            /**
             * Target Request Rate
             * @description HTTP requests per second for one ordered k6 journey.
             */
            target_request_rate?: number | null;
            /**
             * Pre Allocated Vus
             * @default 10
             */
            pre_allocated_vus?: number;
            /**
             * Graceful Stop Seconds
             * @default 30
             */
            graceful_stop_seconds?: number;
            /**
             * Start Users
             * @default 0
             */
            start_users?: number;
            executor_options?: components["schemas"]["ExecutorOptions"] | null;
        };
        /** LoadProfileBody */
        LoadProfileBody: {
            /** @default ramp */
            type?: components["schemas"]["LoadProfileType"];
            /** Max Users */
            max_users: number;
            /** Duration Seconds */
            duration_seconds: number;
        };
        /**
         * LoadProfileType
         * @enum {string}
         */
        LoadProfileType: "ramp" | "spike" | "soak" | "stress";
        /** OrganizationIn */
        OrganizationIn: {
            /** Name */
            name: string;
            /** Slug */
            slug: string;
        };
        /** PlanDiffBody */
        PlanDiffBody: {
            before: components["schemas"]["LoadModel"];
            after: components["schemas"]["LoadModel"];
        };
        /**
         * PlanRequest
         * @description Everything the Planner needs to draft a LoadModel.
         */
        PlanRequest: {
            /** Target Base Url */
            target_base_url: string;
            /** Endpoints */
            endpoints: components["schemas"]["EndpointSpec"][];
            /**
             * Goal
             * @default
             */
            goal?: string;
            /** Project Id */
            project_id?: string | null;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
            /**
             * Max Users
             * @default 100
             */
            max_users?: number;
            /**
             * Duration Seconds
             * @default 300
             */
            duration_seconds?: number;
            /** @default ramp */
            profile_type?: components["schemas"]["LoadProfileType"];
            /**
             * Environment
             * @default
             */
            environment?: string;
            /**
             * Insecure Tls
             * @default false
             */
            insecure_tls?: boolean;
            /** Thresholds */
            thresholds?: components["schemas"]["Threshold"][] | null;
            /**
             * Traffic Sample Rate
             * @description Request rate selected from a local aggregate sample.
             * @default false
             */
            traffic_sample_rate?: boolean;
            /** Target Request Rate */
            target_request_rate?: number | null;
            /**
             * Ramp Request Rate
             * @default false
             */
            ramp_request_rate?: boolean;
            /** Test Intent */
            test_intent?: ("release" | "peak" | "breaking_point" | "spike" | "endurance" | "rate_limit" | "smoke") | null;
            /**
             * Success Criteria
             * @description Business statements the test must prove, one per item, e.g. 'checkout returns an order ID at 125 req/s'.
             */
            success_criteria?: string[];
            /** Target Iteration Rate */
            target_iteration_rate?: number | null;
            /** Stages */
            stages?: components["schemas"]["Stage"][] | null;
            executor_options?: components["schemas"]["ExecutorOptions"] | null;
            /** @description A journey built by exploring the API (POST /api/explore). The plan keeps it exactly; the workload settings above still apply. */
            explored_journey?: components["schemas"]["Scenario"] | null;
            /**
             * Explored Journeys
             * @description Several weighted journeys, one per main transaction (POST /api/transactions). Kept exactly; a requests-per-second target is split across them by weight.
             */
            explored_journeys?: components["schemas"]["Scenario"][] | null;
            /**
             * Data File Id
             * @description An uploaded data file (POST /api/data) the plan reads values from.
             */
            data_file_id?: string | null;
            /** Data Row Mode */
            data_row_mode?: string | null;
            /**
             * Draft Id
             * @description A saved test (plan_id) in the same project to update as a new revision instead of creating a new test. Earlier scripts and runs keep the revision they were made from.
             */
            draft_id?: string | null;
            /**
             * Base Revision
             * @description The revision the tester started from (the plan's load_model.guided_post_revision). Refused with 409 when the saved test has moved on since.
             */
            base_revision?: string | null;
        };
        /** PlanReviewBody */
        PlanReviewBody: {
            load_model: components["schemas"]["LoadModel"];
            /** Data Columns */
            data_columns?: string[];
        };
        /** PolicyInput */
        PolicyInput: {
            budgets: components["schemas"]["ReleaseBudgets"];
        };
        /** PreflightBody */
        PreflightBody: {
            load_model?: components["schemas"]["LoadModel"] | null;
            /** Script Id */
            script_id?: string | null;
            /** Data File Id */
            data_file_id?: string | null;
            /** Headers */
            headers?: {
                [key: string]: string;
            } | null;
            /** Expected Plan Revision */
            expected_plan_revision?: string | null;
        };
        /** PricesIn */
        PricesIn: {
            /** Prices */
            prices: {
                [key: string]: number[];
            };
        };
        /** ProjectBody */
        ProjectBody: {
            /** Name */
            name: string;
            /**
             * Description
             * @default
             */
            description?: string;
            /**
             * Target Url
             * @default
             */
            target_url?: string;
            /**
             * Environment
             * @default staging
             */
            environment?: string;
            /**
             * Default Runner
             * @default local
             * @enum {string}
             */
            default_runner?: "local" | "github";
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /**
             * Framework Name
             * @default
             */
            framework_name?: string;
            /** Ci */
            ci?: string[];
        };
        /** RateStage */
        RateStage: {
            /** Duration Seconds */
            duration_seconds: number;
            /** Target Rate */
            target_rate: number;
        };
        /** RefineBody */
        RefineBody: {
            /** Instruction */
            instruction: string;
            load_model?: components["schemas"]["LoadModel"] | null;
        };
        /** ReleaseBudgets */
        ReleaseBudgets: {
            /** Max P95 Ms */
            max_p95_ms?: number | null;
            /** Max Error Percent */
            max_error_percent?: number | null;
            /** Min Rps */
            min_rps?: number | null;
            /** Max P95 Regression Percent */
            max_p95_regression_percent?: number | null;
            /** Max Request P95 Regression Percent */
            max_request_p95_regression_percent?: number | null;
            /** Request P95 Regression Percent */
            request_p95_regression_percent?: {
                [key: string]: number;
            };
        };
        /** RequestPreviewBody */
        RequestPreviewBody: {
            load_model: components["schemas"]["LoadModel"];
            /** Data File Id */
            data_file_id?: string | null;
            /** Data Row Mode */
            data_row_mode?: string | null;
            /**
             * Samples
             * @default 3
             */
            samples?: number;
        };
        /**
         * Role
         * @enum {string}
         */
        Role: "executive" | "qa_lead" | "engineer" | "viewer";
        /** RoleIn */
        RoleIn: {
            /** Role */
            role: string;
        };
        /** RunOptions */
        RunOptions: {
            /**
             * Smoke
             * @default false
             */
            smoke?: boolean;
            /** Baseline Id */
            baseline_id?: string | null;
            /**
             * Release Label
             * @default
             */
            release_label?: string;
            /** Expected Plan Revision */
            expected_plan_revision?: string | null;
        };
        /** Sample */
        Sample: {
            /** T */
            t: number;
            /** Rps */
            rps: number;
            /** P95 */
            p95: number | null;
            /** Err */
            err: number | null;
            /** Active Vus */
            active_vus: number | null;
            /** Dropped Iterations */
            dropped_iterations: number;
            /** Requests */
            requests?: number | null;
            /** Failed */
            failed?: number | null;
            /** Throttled */
            throttled?: number | null;
            window?: components["schemas"]["SampleWindow"] | null;
        };
        /** SampleWindow */
        SampleWindow: {
            /** Seconds */
            seconds: number;
            /** Requests */
            requests: number;
            /** P95 */
            p95: number | null;
        };
        /** Scenario */
        Scenario: {
            /** Target Request Rate */
            target_request_rate?: number | null;
            /** Name */
            name: string;
            /**
             * Weight
             * @default 1
             */
            weight?: number;
            /** Steps */
            steps: components["schemas"]["Step"][];
            think_time?: components["schemas"]["ThinkTime"];
        };
        /** ScheduleBody */
        ScheduleBody: {
            /** Interval Hours */
            interval_hours: number;
            /** Script Id */
            script_id: string;
            /** Commit */
            commit: string;
        };
        /** ScriptBody */
        ScriptBody: {
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /** Git Token */
            git_token?: string | null;
            /**
             * Path
             * @default
             */
            path?: string;
        };
        /** Seen */
        Seen: {
            /**
             * Seen At
             * Format: date-time
             */
            seen_at: string;
        };
        /** SetupBody */
        SetupBody: {
            /**
             * Jenkins Url
             * @default
             */
            jenkins_url?: string;
            /**
             * Username
             * @default
             */
            username?: string;
            /** Api Token */
            api_token?: string | null;
            /**
             * Job
             * @default
             */
            job?: string;
            /** Plan Id */
            plan_id?: string | null;
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /**
             * Framework
             * @default
             */
            framework?: string;
            /**
             * Git Credentials Id
             * @default
             */
            git_credentials_id?: string;
        };
        /** SlaProfileBody */
        SlaProfileBody: {
            /** Name */
            name: string;
            /** Thresholds */
            thresholds: {
                [key: string]: unknown;
            }[];
        };
        /** Stage */
        Stage: {
            /** Duration Seconds */
            duration_seconds: number;
            /** Target Users */
            target_users: number;
        };
        /** StatusBody */
        StatusBody: {
            /**
             * Jenkins Url
             * @default
             */
            jenkins_url?: string;
            /**
             * Username
             * @default
             */
            username?: string;
            /** Api Token */
            api_token?: string | null;
            /**
             * Job
             * @default
             */
            job?: string;
            /** Plan Id */
            plan_id?: string | null;
            /** Queue Id */
            queue_id?: number | null;
            /** Build Number */
            build_number?: number | null;
            /**
             * Log Start
             * @default 0
             */
            log_start?: number;
            /**
             * Include Results
             * @default true
             */
            include_results?: boolean;
        };
        /**
         * Step
         * @description A single request within a scenario (one call in a user journey).
         *
         *     Paths, bodies and header values may contain ${name} placeholders filled from a
         *     data-file row OR from a variable captured earlier via `extract`.
         */
        Step: {
            /**
             * Name
             * @description Human-readable label, e.g. 'view products'.
             */
            name: string;
            /** @default GET */
            method?: components["schemas"]["HttpMethod"];
            /**
             * Path
             * @description Path relative to the target base URL.
             */
            path: string;
            /**
             * Body
             * @description JSON body for POST/PUT/PATCH.
             */
            body?: {
                [key: string]: unknown;
            } | null;
            /**
             * Extract
             * @description Values to capture from this response for later steps.
             */
            extract?: components["schemas"]["Extract"][];
            /**
             * Assertions
             * @description Checks on the response body/status beyond a 2xx.
             */
            assertions?: components["schemas"]["Assertion"][];
            /**
             * Graphql Query
             * @description If set, this step is a GraphQL request: the body is sent as {query, variables}. The method should be POST.
             * @default
             */
            graphql_query?: string;
            /** Headers */
            headers?: {
                [key: string]: string;
            };
            /** Query Params */
            query_params?: {
                [key: string]: string;
            };
            think_time?: components["schemas"]["ThinkTime"] | null;
            /**
             * Body Format
             * @description How the body is sent: 'json' (application/json), 'form' (application/x-www-form-urlencoded, for classic login forms), 'multipart' (multipart/form-data: body fields as text parts plus `files`) or 'raw' (`raw_body` sent as is, e.g. XML, with `content_type`).
             * @default json
             * @enum {string}
             */
            body_format?: "json" | "form" | "multipart" | "raw";
            /**
             * Raw Body
             * @description For body_format 'raw': the exact text sent, e.g. an XML document. May contain ${name} placeholders.
             * @default
             */
            raw_body?: string;
            /**
             * Content Type
             * @description For body_format 'raw': the Content-Type sent, e.g. 'application/xml'. Defaults to text/plain.
             * @default
             */
            content_type?: string;
            /**
             * Files
             * @description For body_format 'multipart': the files sent with the text fields.
             */
            files?: components["schemas"]["FilePart"][];
            /**
             * Run Once
             * @description Run this step once before the test (k6 setup()) instead of every iteration, and share what it captures with every virtual user. Only the first steps of a journey can run once, e.g. a login.
             * @default false
             */
            run_once?: boolean;
            /**
             * Once Per User
             * @description Run this step once per virtual user, on its first iteration, and keep what it captures for that user's later iterations. Each virtual user signs in with its own data-file row (row number = user number), so users do not share one account. Only the first steps of a journey.
             * @default false
             */
            once_per_user?: boolean;
            /** @description Send this request again until a condition on its response holds, e.g. an order's status becomes 'completed'. */
            wait_until?: components["schemas"]["WaitUntil"] | null;
            /**
             * Repeat
             * @description Send this request this many times in a row (a simple loop).
             * @default 1
             */
            repeat?: number;
            /**
             * Tags
             * @description Group names for pass rules that cover several requests, e.g. ['writes'].
             */
            tags?: string[];
            /**
             * Kind
             * @description 'websocket' for a WebSocket session, 'grpc' for a gRPC call.
             * @default http
             * @enum {string}
             */
            kind?: "http" | "websocket" | "grpc";
            /** @description The WebSocket session, for kind 'websocket'. */
            ws?: components["schemas"]["WebSocketStep"] | null;
            /** @description The gRPC call, for kind 'grpc'. */
            grpc?: components["schemas"]["GrpcStep"] | null;
        };
        /** StopBody */
        StopBody: {
            /**
             * Jenkins Url
             * @default
             */
            jenkins_url?: string;
            /**
             * Username
             * @default
             */
            username?: string;
            /** Api Token */
            api_token?: string | null;
            /**
             * Job
             * @default
             */
            job?: string;
            /** Plan Id */
            plan_id?: string | null;
            /**
             * Build Number
             * @default 0
             */
            build_number?: number;
        };
        /**
         * SuccessCriterion
         * @description A business statement from Describe and the executable evidence that proves it.
         *
         *     links are stable references: ``check:<step>:<check label>``,
         *     ``threshold:<metric>:<test|step|journey>:<name>`` or ``traffic``.
         */
        SuccessCriterion: {
            /** Text */
            text: string;
            /** Links */
            links?: string[];
        };
        /** SuggestChecksBody */
        SuggestChecksBody: {
            /** Sample Response */
            sample_response: string;
        };
        /** TargetIn */
        TargetIn: {
            /** Url */
            url: string;
        };
        /** TelemetryBody */
        TelemetryBody: {
            /** Pipeline Url */
            pipeline_url: string;
            /** Test */
            test: string;
            /** Environment */
            environment: string;
            sample: components["schemas"]["Sample"];
        };
        /** TestIn */
        TestIn: {
            /** Model */
            model: string;
        };
        /** ThinkTime */
        ThinkTime: {
            /**
             * Min Seconds
             * @default 1
             */
            min_seconds?: number;
            /**
             * Max Seconds
             * @default 3
             */
            max_seconds?: number;
        };
        /**
         * Threshold
         * @description A pass rule. Without `step` or `journey` it applies to the whole test.
         *
         *     metric: p50_ms | p90_ms | p95_ms | p99_ms | median_ms | avg_ms | max_ms | error_rate
         *             | checks_rate (share of response checks that passed, 0..1)
         *     step:    limit the rule to one request (by step name)
         *     journey: limit the rule to one journey (latency rules use the journey's own
         *              duration, excluding think time)
         *     tag:     limit the rule to every request with this tag
         *     page:    a browser page; page metrics (PAGE_METRICS) need it and allow nothing else
         *     abort_on_fail: stop the test early once this rule is clearly broken
         */
        Threshold: {
            /**
             * Metric
             * @description e.g. 'p95_ms', 'error_rate', 'checks_rate'.
             */
            metric: string;
            /**
             * Op
             * @description Comparison operator: '<', '<=', '>', '>='.
             */
            op: string;
            /** Value */
            value: number;
            /**
             * Step
             * @description Apply the rule to one request only (its step name).
             * @default
             */
            step?: string;
            /**
             * Journey
             * @description Apply the rule to one journey only (its name).
             * @default
             */
            journey?: string;
            /**
             * Tag
             * @description Apply the rule to every request with this tag.
             * @default
             */
            tag?: string;
            /**
             * Page
             * @description Apply the rule to one browser page (page metrics).
             * @default
             */
            page?: string;
            /**
             * Abort On Fail
             * @description Stop the test early when this rule fails.
             * @default false
             */
            abort_on_fail?: boolean;
        };
        /** TransactionsRequest */
        TransactionsRequest: {
            /**
             * Endpoints
             * @description The API's routes ({method, path}), from docs or Describe.
             */
            endpoints?: {
                [key: string]: unknown;
            }[];
            /**
             * Journey
             * @description An explored journey (POST /api/explore).
             */
            journey?: {
                [key: string]: unknown;
            } | null;
            /**
             * Traffic Filename
             * @default
             */
            traffic_filename?: string;
            /**
             * Traffic
             * @description Access log, JSON lines, aggregate CSV or HAR, as text.
             * @default
             */
            traffic?: string;
            /**
             * Busiest Hour
             * @description When there is no traffic file: journeys of each transaction in the busiest hour, e.g. {'buy': 1200, 'search': 3000, 'browse': 9000}.
             */
            busiest_hour?: {
                [key: string]: number;
            };
        };
        /** TriggerBody */
        TriggerBody: {
            /**
             * Jenkins Url
             * @default
             */
            jenkins_url?: string;
            /**
             * Username
             * @default
             */
            username?: string;
            /** Api Token */
            api_token?: string | null;
            /**
             * Job
             * @default
             */
            job?: string;
            /** Plan Id */
            plan_id?: string | null;
            /**
             * Test
             * @default all
             */
            test?: string;
            /**
             * Environment
             * @default dev
             */
            environment?: string;
        };
        /** UploadScriptBody */
        UploadScriptBody: {
            /** Project Id */
            project_id?: string | null;
            /**
             * Test Name
             * @default
             */
            test_name?: string;
            /**
             * Filename
             * @default
             */
            filename?: string;
            /** Content */
            content: string;
            /**
             * Target Base Url
             * @default
             */
            target_base_url?: string;
            /**
             * Tool
             * @default k6
             */
            tool?: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** ValidationExplainBody */
        ValidationExplainBody: {
            /** Errors */
            errors: (string | {
                [key: string]: unknown;
            })[];
            /** Load Model */
            load_model?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * WaitUntil
         * @description Send a step again until a condition on its response holds (polling).
         *
         *     The condition uses the same kinds as a check: status, json_path, body_contains or
         *     not_contains. The step stops at the first response that meets it, or after
         *     max_attempts; a k6 check records whether the condition was met.
         */
        WaitUntil: {
            /**
             * Kind
             * @description status | json_path | body_contains | not_contains | response_time | json_shape
             */
            kind: string;
            /**
             * Op
             * @description eq | ne | contains | gt | lt | exists
             * @default eq
             */
            op?: string;
            /**
             * Path
             * @description For json_path: dotted field, e.g. 'data.id'.
             * @default
             */
            path?: string;
            /**
             * Value
             * @description Expected value (as text).
             * @default
             */
            value?: string;
            /**
             * Max Attempts
             * @description Most requests to send before giving up.
             * @default 10
             */
            max_attempts?: number;
            /**
             * Interval Seconds
             * @description Pause between attempts, in seconds.
             * @default 1
             */
            interval_seconds?: number;
        };
        /**
         * WebSocketStep
         * @description A WebSocket session: connect to the step's path, send messages, wait for a reply, hold, close.
         */
        WebSocketStep: {
            /** Messages */
            messages?: components["schemas"]["WsMessage"][];
            /**
             * Send Interval Ms
             * @description Pause between messages.
             * @default 0
             */
            send_interval_ms?: number;
            expect?: components["schemas"]["WsExpect"] | null;
            /**
             * Reply Timeout Seconds
             * @default 5
             */
            reply_timeout_seconds?: number;
            /**
             * Hold Seconds
             * @description How long the connection stays open after the reply (or the last send).
             * @default 5
             */
            hold_seconds?: number;
        };
        /** WorkflowConnection */
        WorkflowConnection: {
            /** Repository */
            repository: string;
            /** Workflow */
            workflow: string;
            /** Ref */
            ref: string;
            /** Test */
            test: string;
            /** Environment */
            environment: string;
            /** Target */
            target: string;
            /** Runner */
            runner: string;
            /** Workload */
            workload: string;
            /**
             * Artifact
             * @default
             */
            artifact?: string;
            /**
             * Script Path
             * @default
             */
            script_path?: string;
            /**
             * Environment Path
             * @default
             */
            environment_path?: string;
        };
        /** WorkloadBody */
        WorkloadBody: {
            /** Name */
            name: string;
            load_profile: components["schemas"]["LoadProfile"];
            /** Thresholds */
            thresholds?: components["schemas"]["Threshold"][];
        };
        /** WorkspaceDraft */
        WorkspaceDraft: {
            /** Payload */
            payload: {
                [key: string]: components["schemas"]["JsonValue"];
            };
        };
        /** WorkspaceSession */
        WorkspaceSession: {
            /** Managed */
            managed: boolean;
        };
        /**
         * WsExpect
         * @description The reply a WebSocket step waits for: text it contains, or a JSON field's value.
         */
        WsExpect: {
            /**
             * Kind
             * @default contains
             * @enum {string}
             */
            kind?: "contains" | "json_field";
            /**
             * Path
             * @description JSON field path, e.g. type or data.symbol.
             * @default
             */
            path?: string;
            /** Value */
            value: string;
        };
        /**
         * WsMessage
         * @description One text message a WebSocket step sends; may contain ${name} placeholders.
         */
        WsMessage: {
            /** Text */
            text: string;
        };
        /** ImportBody */
        perfagent__api__git_import_routes__ImportBody: {
            /**
             * Repo Url
             * @default
             */
            repo_url?: string;
            /**
             * Branch
             * @default main
             */
            branch?: string;
            /** Git Token */
            git_token?: string | null;
            /** Project Id */
            project_id?: string | null;
            /**
             * Framework Path
             * @default
             */
            framework_path?: string;
            /**
             * Test
             * @default
             */
            test?: string;
            /** Secrets */
            secrets?: {
                [key: string]: string;
            };
            /** Expected Commit */
            expected_commit?: string | null;
        };
        /** ImportBody */
        perfagent__api__github_actions__ImportBody: {
            /**
             * Release
             * @default
             */
            release?: string;
            /** Receipt */
            receipt: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    api_timings_api_timings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `slow_request_ms`, `routes` (method, route, count, avg_ms, max_ms, avg_queries, max_queries, errors). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    notifications_api_notifications_get: {
        parameters: {
            query?: {
                since?: string | null;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The newest notification items and the hosted read time. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mark_seen_api_notifications_seen_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Seen"];
            };
        };
        responses: {
            /** @description The updated read time in hosted mode. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_settings_api_export_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `allowed_hosts`, `ci_options`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    export_git_api_scripts__script_id__export_git_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportBody"];
            };
        };
        responses: {
            /** @description `framework`, `test`, `repo_url`, `branch`, `commit`, `changed`, `files`, `required_secrets`, `warnings`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_zip_api_scripts__script_id__export_zip_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportBody"];
            };
        };
        responses: {
            /** @description A .zip file, as an attachment. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    git_scan_api_git_scan_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GitSource"];
            };
        };
        responses: {
            /** @description `repo_url`, `branch`, `commit`, `frameworks` (importable tests), `other_scripts` (viewable), `truncated`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    git_import_api_git_import_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["perfagent__api__git_import_routes__ImportBody"];
            };
        };
        responses: {
            /** @description `plan_id`, `load_model`, `framework`, `test`, `commit`, `data_file_id`, `data_fields`, `missing_secrets`, `warnings`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    git_script_api_git_script_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScriptBody"];
            };
        };
        responses: {
            /** @description The script's path, tool and content. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jenkins_settings_api_jenkins_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `allowed_hosts`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    jenkins_trigger_api_jenkins_trigger_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TriggerBody"];
            };
        };
        responses: {
            /** @description `queue_id` (to follow), `job`, `warnings`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jenkins_status_api_jenkins_status_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StatusBody"];
            };
        };
        responses: {
            /** @description `state`, `build_number`, `build_url`, `log` (+ `log_next`, `log_more`), `result`, `results`, `verdict`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jenkins_stop_api_jenkins_stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StopBody"];
            };
        };
        responses: {
            /** @description `stopped`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jenkins_setup_job_api_jenkins_setup_job_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SetupBody"];
            };
        };
        responses: {
            /** @description `action` (created / updated), `job`, `warnings`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_integrations_api_integrations_get: {
        parameters: {
            query?: {
                plan_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `plan_id`, `git`, `jenkins`, `saved`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    forget_integrations_api_integrations_delete: {
        parameters: {
            query: {
                section: string;
                plan_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description What remains saved: `plan_id`, `git`, `jenkins`, `saved`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_config_api_chat_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `enabled`, `max_turns`, `max_message_chars`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    list_sessions_api_chat_sessions_get: {
        parameters: {
            query?: {
                limit?: number;
                project_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `sessions`: id, title, status, turns, linked plan. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_session_api_chat_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatMessageBody"];
            };
        };
        responses: {
            /** @description The conversation view: messages, the draft so far, what is still missing. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_view_api_chat_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The conversation view. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_session_api_chat_sessions__session_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `deleted`: the conversation id. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_message_api_chat_sessions__session_id__messages_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatMessageBody"];
            };
        };
        responses: {
            /** @description The updated conversation view. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    build_plan_api_chat_sessions__session_id__build_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ChatBuildBody"] | null;
            };
        };
        responses: {
            /** @description The conversation view, including `plan` (ready for review). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reporting_runs_api_reporting_runs_get: {
        parameters: {
            query?: {
                role?: components["schemas"]["Role"];
                /** @description Filter by target base URL */
                target?: string | null;
                /** @description pass | fail | inconclusive */
                verdict?: string | null;
                limit?: number;
                offset?: number;
                since?: string | null;
                until?: string | null;
                plan_id?: string | null;
                project_id?: string | null;
                environment?: string | null;
                release_label?: string | null;
                include_overview?: boolean;
                run_id?: string[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `role`, `count`, `total`, `runs` and optional `overview`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reporting_trend_api_reporting_trend_get: {
        parameters: {
            query?: {
                metric?: string;
                /** @description Filter by target base URL */
                target?: string | null;
                /** @description Filter by plan */
                plan_id?: string | null;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `metric`, `target`, `plan_id`, `points`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approve_release_policy_api_runs__run_id__release_policy_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PolicyInput"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_release_policies_api_plans__plan_id__release_policies_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_workspace_draft_api_projects__project_id__drafts__stage__get: {
        parameters: {
            query?: {
                plan_id?: string | null;
            };
            header?: never;
            path: {
                project_id: string;
                stage: "describe" | "review" | "quick";
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_workspace_draft_api_projects__project_id__drafts__stage__put: {
        parameters: {
            query?: {
                plan_id?: string | null;
            };
            header?: never;
            path: {
                project_id: string;
                stage: "describe" | "review" | "quick";
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkspaceDraft"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_ci_result_api_projects__project_id__ci_results_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_import_ci_result_api_projects__project_id__ci_results_post"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_k6_result_artifact_api_projects__project_id__imported_results_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_import_k6_result_artifact_api_projects__project_id__imported_results_post"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    analyze_ci_report_api_runs__run_id__ci_analysis_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_ci_publishers_api_projects__project_id__ci_publishers_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_ci_publisher_api_projects__project_id__ci_publishers_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CiPublisherBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_ci_publisher_api_projects__project_id__ci_publishers__publisher_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                publisher_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_ci_result_api_ci_publishers__publisher_id__results_post: {
        parameters: {
            query?: never;
            header?: {
                authorization?: string;
            };
            path: {
                publisher_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_publish_ci_result_api_ci_publishers__publisher_id__results_post"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_telemetry_api_ci_publishers__publisher_id__telemetry_post: {
        parameters: {
            query?: never;
            header?: {
                authorization?: string;
            };
            path: {
                publisher_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TelemetryBody"];
            };
        };
        responses: {
            /** @description Whether the sample was accepted. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    release_timeline_api_projects__project_id__release_timeline_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_projects_api_projects_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_project_api_projects_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_project_api_projects__project_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_project_api_projects__project_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `deleted` (project ID), `name`, `tests` (how many tests were removed). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    project_dashboard_api_projects__project_id__dashboard_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    admin_dashboard_api_admin_dashboard_get: {
        parameters: {
            query?: never;
            header?: {
                "x-perfagent-admin"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    attach_test_api_plans__plan_id__project_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AttachBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_workloads_api_plans__plan_id__workloads_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_workload_api_plans__plan_id__workloads_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkloadBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_github_workflow_api_projects__project_id__github_workflows__plan_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkflowConnection"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    github_execution_option_api_plans__plan_id__github_actions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dispatch_github_run_api_plans__plan_id__github_actions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LaunchBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    github_prelaunch_api_plans__plan_id__github_actions_prelaunch_get: {
        parameters: {
            query?: {
                script_id?: string | null;
            };
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    github_run_status_api_plans__plan_id__github_actions__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
                run_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_github_run_api_plans__plan_id__github_actions__run_id__import_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
                run_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["perfagent__api__github_actions__ImportBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    recent_external_runs_api_external_runs_get: {
        parameters: {
            query?: {
                project_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    project_external_runs_api_projects__project_id__external_runs_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    external_run_api_projects__project_id__external_runs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_external_run_api_projects__project_id__external_runs__job_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    me_api_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    create_organization_api_organizations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OrganizationIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_members_api_organization_members_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    invite_api_organization_invitations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InvitationIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_invitation_api_organization_invitations__invitation_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                invitation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    accept_invitation_api_invitations_accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_member_api_organization_members__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    change_role_api_organization_members__user_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_organization_api_organization_export_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    usage_api_organization_usage_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    set_limits_api_organization_limits_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LimitsIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    schedule_deletion_api_organization_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeleteIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_deletion_api_organization_deletion_cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    list_targets_api_organization_targets_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    add_target_api_organization_targets_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TargetIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    verify_target_api_organization_targets__target_id__verify_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                target_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_target_api_organization_targets__target_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                target_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_schedule_api_projects__project_id__schedules__plan_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_schedule_api_projects__project_id__schedules__plan_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScheduleBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_schedule_api_projects__project_id__schedules__plan_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    azure_connection_api_projects__project_id__azure_pipelines_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_connection_api_projects__project_id__azure_pipelines_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AzureConnection"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    disconnect_api_projects__project_id__azure_pipelines_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    azure_branches_api_projects__project_id__azure_pipelines_branches_get: {
        parameters: {
            query: {
                pipeline: number;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    azure_pools_api_projects__project_id__azure_pipelines_pools_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    recheck_azure_files_api_projects__project_id__azure_pipelines__plan_id__recheck_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AzureFileCheck"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    launch_azure_api_projects__project_id__azure_pipelines__plan_id__dispatch_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AzureLaunch"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_diff_api_plan_diff_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlanDiffBody"];
            };
        };
        responses: {
            /** @description `changes` (each `path`, `kind` added/removed/changed, `before`, `after`, `label`), `counts`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refine_api_plan__plan_id__refine_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefineBody"];
            };
        };
        responses: {
            /** @description `proposed` (plan), `changes`, `counts`, `findings`, `errors`, `explanation`, `notes`, `guardrail`, `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_improvements_api_plans__plan_id__improvements_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImprovementsBody"];
            };
        };
        responses: {
            /** @description `suggestions` (each `id`, `kind`, `title`, `why`, `changes`, `proposed`). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_improvements_ai_api_plans__plan_id__improvements_ai_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImprovementsBody"];
            };
        };
        responses: {
            /** @description `suggestions` (each `id`, `title`, `why`, `instruction`), `guardrail`, `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    explain_api_scripts_explain_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExplainScriptBody"];
            };
        };
        responses: {
            /** @description `summary`, `target`, `requests`, `load`, `thresholds`, `notes`, `ai_summary`, `ai_notes`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    extract_api_scripts_extract_plan_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExtractPlanBody"];
            };
        };
        responses: {
            /** @description `load_model`, `findings`, `errors`, `warnings`, `fidelity` (rows of `area`, `item`, `status` preserved/changed/unsupported, `source`, `result`, `note`), `fidelity_summary` (counts per status, `total`, and per-area counts in `areas`). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    extract_saved_api_scripts__script_id__extract_plan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `plan_id`, `script_id`, `load_model`, `findings`, `errors`, `warnings`, `fidelity`, `fidelity_summary`, `changes`, `accept`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    explain_validation_api_validation_explain_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ValidationExplainBody"];
            };
        };
        responses: {
            /** @description `items` (each `error`, `location`, `explanation`, `suggested_fix`, `source`), `ai_used`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    diagnose_verify_failure_api_scripts__script_id__diagnose_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DiagnoseBody"];
            };
        };
        responses: {
            /** @description `diagnosis` (`kind`, `cause`, `evidence`, `confidence`, `fix_title`, `instruction`, `next_step`), `from_plan`, `proposal`, `script_proposal` (`content`, `summary`, `edits`), `weakens`, `note`, `guardrail`, `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    diagnose_smoke_failure_api_scripts__script_id__diagnose_run_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DiagnoseRunBody"];
            };
        };
        responses: {
            /** @description The same fields as diagnose, plus `result_id`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    check_token_connection_api_projects__project_id__github_connection_token_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    connection_status_api_projects__project_id__github_connection_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_connection_api_projects__project_id__github_connection_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    disconnect_api_projects__project_id__github_connection_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    connection_workflows_api_projects__project_id__github_connection_workflows_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    finish_connection_api_github_app_callback_get: {
        parameters: {
            query?: {
                state?: string;
                code?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_push_access_api_projects__project_id__git_push_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `repo_url`, `saved`, `checked_at`, `via` (`saved`, `machine`, `github_connection` or null), `push_checked`, `method` (`token`, `machine` or null). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_push_access_api_projects__project_id__git_push_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description the same fields as reading saved Git push access. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_push_access_api_projects__project_id__git_push_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description the same fields as reading saved Git push access. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sample_project_status_api_sample_project_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `exists`; when it exists also `project_id`, `plan_id` and `latest_run_id`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    add_sample_project_api_sample_project_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `project_id`, `plan_id`, `latest_run_id`, `created` (false when it already existed). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    practice_shop_status_api_sample_project_practice_shop_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `running`, and `url` and `command` to start it; `hosted` in a hosted workspace. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    ai_quality_api_ai_quality_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    list_data_files_api_projects__project_id__data_files_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refresh_data_file_api_projects__project_id__data_files__data_file_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                data_file_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_refresh_data_file_api_projects__project_id__data_files__data_file_id__post"];
            };
        };
        responses: {
            /** @description `file`, `warnings`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ai_costs_api_ai_costs_get: {
        parameters: {
            query?: {
                month?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_prices_api_ai_prices_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    put_prices_api_ai_prices_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PricesIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ai_settings_api_ai_settings_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    clear_cache_api_ai_cache_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    test_model_api_ai_settings_test_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TestIn"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `status`, `database` (backend, host, name, schema state). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    workspace_session_api_workspace_session_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `managed`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceSession"];
                };
            };
        };
    };
    tools_api_tools_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `tools` (names), `details` (list of `tool`, `label`, `filename`, `primary`, `experimental`, `runs_in_perfagent`, `summary`, `known_gaps`). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    get_audit_api_audit_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `events`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    usage_total_api_usage_total_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `tokens`, `cost_usd`, `ai_calls`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    get_traces_api_traces_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `traces`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_runs_api_runs_get: {
        parameters: {
            query?: {
                limit?: number;
                project_id?: string | null;
                include_active?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `runs` and optional `active_runs`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    home_queue_api_home_queue_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Bounded lists for the Home queue, each filtered to readable projects. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    list_sla_api_sla_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `profiles`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    create_sla_api_sla_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SlaProfileBody"];
            };
        };
        responses: {
            /** @description `id`, `name`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sla_usage_api_sla_usage_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `profiles`: `id`, `tests`, `met`, `missed`, `not_run`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    delete_sla_api_sla__sla_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sla_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `deleted`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    runs_trend_api_runs_trend_get: {
        parameters: {
            query?: {
                plan_id?: string;
                limit?: number;
                workload_version?: string;
                mode?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `points`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_saved_report_api_runs__result_id__saved_report_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                result_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The saved report. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ask_about_run_api_runs__result_id__ask_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                result_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AskRunBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_next_experiment_api_runs__result_id__next_experiment_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                result_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suggest_guided_post_notes_api_guided_post_notes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GuidedNotesBody"];
            };
        };
        responses: {
            /** @description Optional suggested settings and one clarification question. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guided_post_columns_api_guided_post_columns_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_guided_post_columns_api_guided_post_columns_post"];
            };
        };
        responses: {
            /** @description `fields` and `row_count`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    describe_import_api_describe_import_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_describe_import_api_describe_import_post"];
            };
        };
        responses: {
            /** @description A target and supported requests. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    describe_read_api_projects__project_id__describe_read_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "multipart/form-data": components["schemas"]["Body_describe_read_api_projects__project_id__describe_read_post"];
            };
        };
        responses: {
            /** @description `target`, `source`, suggested `steps`, `left_out` operations with reasons, and `needs`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    describe_sample_api_projects__project_id__describe_sample_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_describe_sample_api_projects__project_id__describe_sample_post"];
            };
        };
        responses: {
            /** @description Status, elapsed milliseconds, masked request and response previews, and response field names. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    describe_try_request_api_describe_try_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
            /** @description `status`, `elapsed_ms`, `request` (`method`, `url`, `headers`, `body`), `response` (`content_type`, `body`, `truncated`, `redirect`), `fields`, `unresolved`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guided_post_api_projects__project_id__guided_post_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_guided_post_api_projects__project_id__guided_post_post"];
            };
        };
        responses: {
            /** @description `plan_id` and `evaluation`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_data_api_data_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_data_api_data_post"];
            };
        };
        responses: {
            /** @description `data_file_id`, `filename`, `fields`, `row_count`, `source_format`, `warnings`, `sample_rows`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_data_file_api_data__data_file_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                data_file_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `data_file_id`, `filename`, `fields`, `row_count`, `source_format`, `sample_rows`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_endpoints_api_api_import_endpoints_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_import_endpoints_api_api_import_endpoints_post"];
            };
        };
        responses: {
            /** @description `endpoints` (method, path, example body, and evidence: `expected_statuses`, `response_fields`, `call_count`, `correlations`; from curl and JMeter also `headers`, `secret_headers`, `query_params`, `body_format`, `raw_body`, `content_type`, `files`, `extract`, `assertions`), `source`, `base_url`, `warnings`; from JMeter also `suggested_load` and `data_files`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    api_transactions_api_transactions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TransactionsRequest"];
            };
        };
        responses: {
            /** @description `transactions`, `journeys`, `busiest_hour`, `busiest_minute`, `ignored`, `recommendation`, `questions`, `mix_source`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_plan_api_plan_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlanRequest"];
            };
        };
        responses: {
            /** @description `plan_id`, `load_model`, `revision` (the test's revision, or null for a first draft), `evaluation` (grounding checks), `guardrail` (what was redacted), `rationale` (how the plan applies load, from the plan itself), `assumptions` (list of `text`, `source` you/inferred/default, optional `field`), `findings`, `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dynamize_api_dynamize_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DynamizeBody"];
            };
        };
        responses: {
            /** @description `body`, `changed_fields`, `notes`, `guardrail`, `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suggest_checks_api_suggest_checks_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SuggestChecksBody"];
            };
        };
        responses: {
            /** @description `checks`, `notes`, `guardrail` (what was redacted), `usage`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_review_api_plan_review_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlanReviewBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suggest_criterion_links_api_plan_criteria_suggest_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CriterionSuggestBody"];
            };
        };
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    load_profile_api_load_profile_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoadProfileBody"];
            };
        };
        responses: {
            /** @description `load_profile` (stages), `max_users`, `peak_users`, `total_seconds`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_preview_api_request_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RequestPreviewBody"];
            };
        };
        responses: {
            /** @description `steps` — for each: `requests` (method, url, body), `fields` (source of each value), `run_time_values`, `undefined` — plus `row_mode`, `rows_available`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    generate_api_plan__plan_id__generate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GenerateBody"];
            };
        };
        responses: {
            /** @description `script_id`, `plan_id`, `tool`, `filename`, `content`, `reused`, `review_sources`, `experimental` and `known_gaps` (for Locust, JMeter and Gatling, which are experimental). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_plans_api_plans_get: {
        parameters: {
            query?: {
                project_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `plans`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_rule_suggestions_api_plans__plan_id__rule_suggestions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_from_imported_result_api_plans__plan_id__plan_from_result_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `plan_id`, `project_id`, `test_name`, `requests`, `unmatched`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_capacity_api_plans__plan_id__capacity_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_plan_api_plans__plan_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                plan_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `plan_id`, `target`, `goal`, `load_model`, `scripts`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_script_api_scripts__script_id__download_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The script text, as an attachment. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    api_explore_api_explore_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExploreRequest"];
            };
        };
        responses: {
            /** @description `records` (each request and reply, masked), `journey` (plan steps), `captured`, `failed`, `not_tried`, `requests_sent`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    api_preflight_api_preflight_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreflightBody"];
            };
        };
        responses: {
            /** @description Journey requests and checks, or endpoint reachability results. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    api_validate_script_api_scripts__script_id__validate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `ok`, `status`, `message`, `detail`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    edit_script_api_scripts__script_id__edit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EditScriptBody"];
            };
        };
        responses: {
            /** @description `script_id`, `plan_id`, and `script_edited` for a modified version. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_script_api_scripts_upload_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UploadScriptBody"];
            };
        };
        responses: {
            /** @description `script_id`, `plan_id`, `tool`, `filename`, `content`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_available_api_run_available_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `k6` (true / false). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    execution_readiness_api_scripts__script_id__readiness_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `checks`, `execution`, `target`, `smoke_supported`, `verification`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_script_api_scripts__script_id__run_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                script_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["RunOptions"] | null;
            };
        };
        responses: {
            /** @description `run_id`, `status`, `message`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_status_api_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `run_id`, `status`, `message`, `elapsed_s`, `planned_load`, `snapshot`, `logs`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    recover_interrupted_runs_api_projects__project_id__runs_recover_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `recovered`, `failed`, `more`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_stop_api_runs__run_id__stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `run_id`, `status`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_report_api_runs__run_id__report_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `run_id`, `target`, `verdict`, `narrative`, `evaluation`, `diagnostics`, `baseline`, `logs`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_logs_download_api_runs__run_id__logs_download_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The log text, as an attachment. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_report_download_api_runs__run_id__report_download_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description An HTML file, as an attachment. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/html": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_client_summary_api_runs__run_id__summary_get: {
        parameters: {
            query?: {
                client?: string;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description An HTML page. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/html": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_guardrails_api_runs__run_id__guardrails_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description `calls`, `hidden_total`, `hidden`, `flagged`, `blocked_hosts`, `refused`. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    metrics_api_metrics_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Prometheus exposition text (not JSON). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
