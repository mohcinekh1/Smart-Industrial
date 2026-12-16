package com.siip.platform.security;

import java.io.Console;
import java.util.Arrays;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

@Component
@Profile("bootstrap-local")
public class BootstrapAdminRunner implements ApplicationRunner {
    private final BootstrapAdminService bootstrap;
    public BootstrapAdminRunner(BootstrapAdminService bootstrap) { this.bootstrap=bootstrap; }

    @Override public void run(ApplicationArguments args) {
        Console console=System.console();
        if (console==null) throw new IllegalStateException("Une console interactive est nécessaire pour l'initialisation");
        String email=console.readLine("Adresse du premier administrateur : ");
        String name=console.readLine("Nom affiché : ");
        char[] password=console.readPassword("Mot de passe (12 caractères minimum) : ");
        char[] confirmation=console.readPassword("Confirmer le mot de passe : ");
        try {
            if (password==null || confirmation==null || !Arrays.equals(password,confirmation))
                throw new IllegalArgumentException("Les mots de passe ne correspondent pas");
            var id=bootstrap.createFirstAdmin(email,name,password);
            console.printf("Compte administrateur initial créé : %s%n",id);
        } finally {
            if (password!=null) Arrays.fill(password,'\0');
            if (confirmation!=null) Arrays.fill(confirmation,'\0');
        }
    }
}
