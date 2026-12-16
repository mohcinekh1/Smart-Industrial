package com.siip.platform.security;

import java.util.List;
import java.util.UUID;
import org.springframework.security.core.userdetails.User;

/** Session stores the stable account id and credential version, not authorization grants. */
public final class SessionUser extends User {
    private final UUID userId;
    private final int credentialVersion;
    private final UUID credentialId;
    private final int sessionVersion;

    public SessionUser(UUID userId, String passwordHash, int credentialVersion, UUID credentialId) {
        this(userId,passwordHash,credentialVersion,credentialId,1);
    }
    public SessionUser(UUID userId, String passwordHash, int credentialVersion, UUID credentialId,int sessionVersion) {
        super(userId.toString(),passwordHash, true, true, true, true, List.of());
        this.userId=userId;
        this.credentialVersion=credentialVersion;
        this.credentialId=credentialId;
        this.sessionVersion=sessionVersion;
    }
    public UUID userId() { return userId; }
    public int credentialVersion() { return credentialVersion; }
    public UUID credentialId() { return credentialId; }
    public int sessionVersion() { return sessionVersion; }
}
