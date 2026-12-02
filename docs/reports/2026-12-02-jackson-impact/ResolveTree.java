import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.apache.maven.repository.internal.MavenRepositorySystemUtils;
import org.eclipse.aether.artifact.DefaultArtifact;
import org.eclipse.aether.collection.CollectRequest;
import org.eclipse.aether.graph.DependencyNode;
import org.eclipse.aether.repository.LocalRepository;
import org.eclipse.aether.resolution.ArtifactDescriptorRequest;
import org.eclipse.aether.supplier.RepositorySystemSupplier;
import org.eclipse.aether.util.repository.SimpleArtifactDescriptorPolicy;

/** Collect a published root's runtime classpath from a local POM repository. */
class ResolveTree {
    static void visit(DependencyNode parent, List<String> rows) {
        for (DependencyNode child : parent.getChildren()) {
            String scope = child.getDependency().getScope();
            if (scope.equals("runtime") || scope.equals("compile")) {
                rows.add(parent.getArtifact() + "\t" + child.getArtifact() + "\t" + scope);
                visit(child, rows);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        var system = new RepositorySystemSupplier().get();
        try {
            var session = MavenRepositorySystemUtils.newSession();
            session.setOffline(true);
            session.setSystemProperties(System.getProperties());
            session.setArtifactDescriptorPolicy(new SimpleArtifactDescriptorPolicy(false, false));
            session.setLocalRepositoryManager(system.newLocalRepositoryManager(session, new LocalRepository(args[0])));
            var root = new DefaultArtifact(args[1]);
            var pom = system.readArtifactDescriptor(session, new ArtifactDescriptorRequest(root, List.of(), "project"));
            var request = new CollectRequest(pom.getDependencies(), pom.getManagedDependencies(), List.of());
            var tree = system.collectDependencies(session, request.setRootArtifact(root));
            var rows = new ArrayList<String>();
            visit(tree.getRoot(), rows);
            Collections.sort(rows);
            System.out.println("from\tto\teffective_scope");
            rows.forEach(System.out::println);
        } finally {
            system.shutdown();
        }
    }
}
