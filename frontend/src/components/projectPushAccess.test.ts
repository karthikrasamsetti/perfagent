import { describe, expect, it } from 'vitest'
import { gitHost, pushAccessSentence } from './ProjectPushAccess'

describe('gitHost', () => {
  it('recognises each Git host from https and SSH addresses', () => {
    expect(gitHost('https://github.com/org/repo.git')).toBe('github')
    expect(gitHost('git@github.com:org/repo.git')).toBe('github')
    expect(gitHost('https://dev.azure.com/org/project/_git/repo')).toBe('azure')
    expect(gitHost('https://org.visualstudio.com/project/_git/repo')).toBe('azure')
    expect(gitHost('git@ssh.dev.azure.com:v3/org/project/repo')).toBe('azure')
    expect(gitHost('https://gitlab.example.com/group/repo.git')).toBe('gitlab')
    expect(gitHost('https://bitbucket.org/team/repo.git')).toBe('bitbucket')
    expect(gitHost('https://bitbucket.corp.local/scm/proj/repo.git')).toBe('bitbucket-server')
    expect(gitHost('https://git.example.com/repo.git')).toBe('other')
    expect(gitHost(null)).toBe('other')
  })
})

describe('pushAccessSentence', () => {
  it('says when pushes use this computer', () => {
    expect(pushAccessSentence({ repo_url: 'x', saved: true, checked_at: null, via: 'machine', push_checked: true }))
      .toContain("this computer's Git sign-in")
  })
})
